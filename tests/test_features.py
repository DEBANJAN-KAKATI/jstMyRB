"""Templates, sections, export formats, saved resumes, imports and backups, against a temporary data folder. No network."""
import base64
import io
import json
import zipfile
from unittest import mock

from tests.test_app import JOB, SAMPLE, AppTest, client, llm_router, server  # sets the temporary data folder first

RESUME = """Sam Lee
sam@example.com | +1 555 0101 | https://github.com/samlee-sample

EXPERIENCE
Backend Engineer, Fabrikam    Jan 2021 - Mar 2023
- Built a billing service used by 40 teams
- Cut deploy time from 30 to 4 minutes

EDUCATION
Lakeside State University    2016 - 2020
B.S. in Physics

SKILLS
Languages: Python, Rust
"""


class DesignTests(AppTest):
    def test_every_template_fits_one_page_in_every_format(self):
        templates = [t["key"] for t in self.call("get", "/api/status")["templates"]]
        self.assertEqual(len(templates), 5)
        for template in templates:
            with self.subTest(template):
                made = self.tailor(role="Backend Engineer", job_text=JOB, auto_fit=True, style={"template": template, "accent": "#1746d1"}, headline="Engineer", summary="Builds <b>reliable</b> services.")
                self.assertTrue(made["fit"]["fits"])
                for kind in ("pdf", "html", "tex", "docx", "txt", "md", "json"):
                    response = self.call("post", f"/api/resume/{kind}", {"resume": made["resume"], "font_size": made["fit"]["font_size"], "line_height": made["fit"]["line_height"]})
                    if kind == "pdf":
                        self.assertEqual(response.content.count(b"/Type /Page\n") + response.content.count(b"/Type /Page "), 1)
                    elif kind == "docx":
                        with zipfile.ZipFile(io.BytesIO(response.content)) as packed:
                            self.assertIn("Maya Fernandes", packed.read("word/document.xml").decode())

    def test_order_titles_and_hidden_sections(self):
        style = {"order": ["skills", "projects", "education", "coursework", "experiences"], "hidden": ["coursework"], "titles": {"projects": "Selected <Work>"}}
        made = self.tailor(style=style)
        self.assertEqual([s["key"] for s in made["sections"]][:2], ["skills", "projects"])
        self.assertIn("Selected &lt;Work&gt;", made["html"])
        text = self.call("post", "/api/resume/txt", {"resume": made["resume"]}).text
        self.assertLess(text.upper().index("SKILLS"), text.upper().index("SELECTED"))
        self.assertNotIn("COURSEWORK", text.upper())

    def test_bad_style_values_are_ignored(self):
        made = self.tailor(style={"template": "x", "accent": "red;}", "pages": 99, "order": "abc", "titles": [1], "font": "comic"})
        self.assertNotIn("red;}", made["html"])
        self.assertEqual(made["fit"]["max_pages"], 1)

    def test_two_pages(self):
        for n in range(14):
            self.call("post", "/api/profile/items/projects", {"title": f"Project {n}", "bullets": [f"Built part {n} of a long system with many careful details " * 3] * 3})
        ids = [p["id"] for p in self.call("get", "/api/profile")["projects"]]
        body = {"project_ids": ids, "tiers": {i: "3" for i in ids}, "auto_fit": True}
        one, made = self.tailor(**body), self.tailor(**body, style={"pages": 2})
        self.assertGreater(len(made["resume"]["projects"]), len(one["resume"]["projects"]))
        self.assertTrue(made["fit"]["fits"], made["fit"])
        self.assertEqual(made["fit"]["pages"], 2)

    def test_entries_and_skills_for_one_resume_only(self):
        before = self.call("get", "/api/profile")
        key = next(iter(before["skills"]))
        made = self.tailor(skill_entries={key: ["Elixir"]}, entry_ids={"awards_medals": []})
        row = next(s for s in made["resume"]["skills"] if s["key"] == key)
        self.assertTrue(row["custom"] and "Elixir" in row["entries"])
        self.assertEqual(made["resume"]["awards_medals"], [])
        self.assertEqual(self.call("get", "/api/profile"), before)

    def test_own_section(self):
        self.call("post", "/api/profile/items/other", {"title": "x"}, 400)
        self.call("post", "/api/profile/items/other", {"section": "Languages", "title": "Portuguese", "details": "Native"})
        made = self.tailor()
        self.assertIn("other:Languages", [s["key"] for s in made["sections"]])
        self.assertIn("Portuguese", made["html"])

    def test_summary_draft_without_ai(self):
        made = self.call("post", "/api/resume_summary", {"role": "Backend Engineer", "company": "Contoso", "job_text": JOB})
        self.assertEqual(made["source"], "draft")
        self.assertTrue(made["text"])


class SavedResumeTests(AppTest):
    def setUp(self):
        super().setUp()
        for saved in self.call("get", "/api/resumes"):
            self.call("delete", f"/api/resumes/{saved['id']}")

    def test_life_of_a_saved_resume(self):
        made = self.tailor(role="Backend Engineer")
        body = {"name": "First", "job": {"role": "Backend Engineer", "company": "Contoso", "text": ""}, "state": {"category": "sde"}, "resume": made["resume"]}
        saved = self.call("post", "/api/resumes", body)
        self.assertEqual(self.call("get", f"/api/resumes/{saved['id']}")["state"], {"category": "sde"})
        self.call("post", "/api/resumes", {**body, "name": " "}, 400)
        self.call("patch", f"/api/resumes/{saved['id']}", {"name": "Second"})
        self.call("post", f"/api/resumes/{saved['id']}/copy")
        self.assertEqual(len(self.call("get", "/api/resumes")), 2)
        self.call("delete", f"/api/resumes/{saved['id']}")
        self.assertEqual(len(self.call("get", "/api/resumes")), 1)
        self.call("get", f"/api/resumes/{saved['id']}", status=404)

    def test_backup_brings_everything_back(self):
        made = self.tailor()
        self.call("post", "/api/resumes", {"name": "Kept", "job": {}, "state": {}, "resume": made["resume"]})
        self.call("post", "/api/tracker", {"company": "Contoso", "role": "Engineer", "stage": "Interview", "job_url": "https://example.com/job", "resume": made["resume"]})
        llm_router.save_settings({"openai_api_key": "sk-secret"})
        backup = self.call("get", "/api/backup")
        self.assertNotIn("sk-secret", json.dumps(backup))
        for saved in self.call("get", "/api/resumes"):
            self.call("delete", f"/api/resumes/{saved['id']}")
        for item in server.db.get_applications():
            server.db.delete_application(item["id"])
        self.call("post", "/api/profile/reset")
        for _ in range(2):  # restoring twice must not double anything
            self.call("post", "/api/profile/import", backup)
        self.assertEqual([r["name"] for r in self.call("get", "/api/resumes")], ["Kept"])
        board = self.call("get", "/api/tracker")["board"]
        self.assertEqual([(a["company"], a["job_url"]) for a in board["Interview"]], [("Contoso", "https://example.com/job")])
        self.assertEqual(self.call("get", "/api/profile")["personal_info"]["name"], SAMPLE["personal_info"]["name"])


class ImportTests(AppTest):
    def read(self, **body):
        return self.call("post", "/api/import/read", body)

    def check(self, preview):
        found = {i["section"] for i in preview["items"]}
        self.assertLessEqual({"experiences", "education", "skills"}, found)
        self.assertEqual(len({i["key"] for i in preview["items"]}), len(preview["items"]))

    def test_text_is_read_and_only_chosen_entries_are_saved(self):
        preview = self.read(text=RESUME)
        self.check(preview)
        job = next(i for i in preview["items"] if i["section"] == "experiences")
        self.assertEqual(len(job["bullets"]), 2)
        self.assertEqual(job["label"], "Backend Engineer at Fabrikam")
        before = self.call("get", "/api/profile")
        self.assertEqual(self.call("post", "/api/import/apply", {"import_id": preview["import_id"], "keys": [job["key"]]})["added"], 1)
        after = self.call("get", "/api/profile")
        self.assertEqual(len(after["experiences"]), len(before["experiences"]) + 1)
        self.assertEqual(after["education"], before["education"])
        self.assertTrue(all(i["status"] == "duplicate" for i in self.read(text=RESUME)["items"] if i["section"] == "experiences"))

    def test_own_pdf_and_word_files_can_be_read_back(self):
        made = self.tailor()
        for kind in ("pdf", "docx"):
            raw = client.post(f"/api/resume/{kind}", json={"resume": made["resume"]}).content
            self.check(self.read(filename=f"me.{kind}", data_base64=base64.b64encode(raw).decode()))

    def test_bad_files_are_explained(self):
        for body in ({"text": " "}, {"filename": "a.pdf", "data_base64": base64.b64encode(b"nope").decode()}, {"filename": "a.docx", "data_base64": "!!"}, {"filename": "a.exe", "data_base64": "AAAA"}):
            self.assertIn("detail", self.call("post", "/api/import/read", body, 400))
        self.call("post", "/api/import/apply", {"import_id": "gone", "keys": ["1"]}, 410)

    def test_json_resume_goes_out_and_comes_back(self):
        out = self.call("post", "/api/resume/json", {"resume": self.tailor()["resume"]})
        self.assertEqual(out["basics"]["name"], "Maya Fernandes")
        self.call("post", "/api/profile/import", out)
        back = self.call("get", "/api/profile")
        self.assertEqual(back["personal_info"]["name"], "Maya Fernandes")
        self.assertTrue(back["experiences"][0]["bullets"])


class SmallTests(AppTest):
    def test_job_links_must_be_web_links(self):
        body = {"company": "Contoso", "role": "Engineer"}
        self.call("post", "/api/tracker", {**body, "job_url": "javascript:alert(1)"}, 400)
        made = self.call("post", "/api/tracker", {**body, "stage": "Offer", "job_url": "https://example.com/1"})
        self.assertEqual(made["metrics"]["offer_rate"], 100)

    def test_cost(self):
        self.assertEqual(llm_router.estimate_cost("ollama", "any", 1000, 1000), 0)
        self.assertIsNone(llm_router.estimate_cost("openai", "not-a-model", 1000, 1000))
        self.assertAlmostEqual(llm_router.estimate_cost("openai", "gpt-4o-mini", 1_000_000, 1_000_000), 0.75)

    def test_sample_person_leaves_when_a_resume_is_imported(self):
        with mock.patch.object(server.pm, "is_sample", return_value=True):
            preview = self.call("post", "/api/import/read", {"text": RESUME})
            self.assertTrue(all(i["status"] == "new" for i in preview["items"]))
            self.call("post", "/api/import/apply", {"import_id": preview["import_id"], "keys": [i["key"] for i in preview["items"]]})
        self.assertNotIn("Maya", json.dumps(self.call("get", "/api/profile")))
