"""The web app's API, against a temporary data folder. No network."""
import json
import os
import re
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

os.environ["JSTMYRB_HOME"] = tempfile.mkdtemp()  # never touch the real vault
for _name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
    os.environ.pop(_name, None)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from fastapi.testclient import TestClient  # noqa: E402

import server  # noqa: E402
from agent import llm_router  # noqa: E402
from agent.categories import detect_category, resolve_category  # noqa: E402
from agent.db import Database  # noqa: E402
from agent.github_tracker import GitHubError, username_from  # noqa: E402
from agent.portfolio_export import is_template_bullet  # noqa: E402
from agent.profile_manager import SAMPLE_PATH, ProfileManager  # noqa: E402

client = TestClient(server.app)
with open(SAMPLE_PATH, encoding="utf-8") as _handle:
    SAMPLE = json.load(_handle)
JOB = "We need Python, FastAPI, Kafka and Kubernetes. Kafka experience matters. COBOL is a plus."


class AppTest(unittest.TestCase):
    def setUp(self):
        self.call("post", "/api/profile/import", SAMPLE)
        for app in server.db.get_applications():
            server.db.delete_application(app["id"])
        llm_router.save_settings({})

    def call(self, method, path, body=None, status=200):
        response = client.request(method.upper(), path, **({"json": body} if body is not None else {}))
        self.assertEqual(response.status_code, status, response.text[:500])
        return response.json() if response.headers["content-type"].startswith("application/json") else response

    def tailor(self, **body):
        return self.call("post", "/api/resume/tailor", body)


class VaultTests(AppTest):
    def test_import_rejects_other_files_and_keeps_the_vault(self):
        before = self.call("get", "/api/profile")
        for bad in ({}, {"foo": 1}, {"projects": "text"}, {"skills": []}):
            self.assertIn("detail", self.call("post", "/api/profile/import", bad, 400))
        self.assertEqual(self.call("get", "/api/profile"), before)

    def test_partial_vault_works_everywhere(self):
        self.call("post", "/api/profile/import", {"projects": [{"title": "Only this"}]})
        result = self.tailor(role="Engineer", job_text=JOB, auto_fit=True)
        self.assertNotIn("None", result["html"])
        self.call("post", "/api/resume/pdf", {"resume": result["resume"]})
        self.call("post", "/api/resume/tex", {"resume": result["resume"]})
        self.call("post", "/api/cover_letter", {"company": "A", "role": "B"})

    def test_ids_stay_unique_after_deleting(self):
        ids = [self.call("post", "/api/profile/items/projects", {"title": "Same title"})["id"] for _ in range(3)]
        self.call("delete", f"/api/profile/items/projects/{ids[0]}")
        ids.append(self.call("post", "/api/profile/items/projects", {"title": "Same title"})["id"])
        self.assertEqual(len(set(ids)), 4)
        self.assertEqual(sum(p["title"] == "Same title" for p in self.call("get", "/api/profile")["projects"]), 3)

    def test_every_section_can_be_added_edited_and_deleted(self):
        required = {"education": {"institution": "U"}, "experiences": {"role": "R", "company": "C"}, "projects": {"title": "T"},
                    "patents_certifications": {"title": "T"}, "pors_achievements": {"title": "T"}, "awards_medals": {"title": "T"}}
        for section, values in required.items():
            with self.subTest(section):
                self.call("post", f"/api/profile/items/{section}", {}, 400)
                item = self.call("post", f"/api/profile/items/{section}", values)
                field = next(iter(values))
                self.assertEqual(self.call("put", f"/api/profile/items/{section}/{item['id']}", {field: "New"})[field], "New")
                self.call("put", f"/api/profile/items/{section}/{item['id']}", {field: " "}, 400)
                self.call("delete", f"/api/profile/items/{section}/{item['id']}")
                self.call("delete", f"/api/profile/items/{section}/{item['id']}", status=404)
        self.call("post", "/api/profile/items/personal_info", {}, 404)

    def test_editing_bullets_updates_every_tier(self):
        item = self.call("put", "/api/profile/items/projects/proj_transit", {"bullets": ["One.", " ", "Two.", "Three.", "Four."]})
        self.assertEqual(item["bullets"], ["One.", "Two.", "Three.", "Four."])
        self.assertEqual(item["points_tier"], {"1": ["One."], "2": ["One.", "Two."], "3": ["One.", "Two.", "Three."]})
        item = self.call("put", "/api/profile/items/projects/proj_transit/bullet", {"old": "One.", "new": "Uno."})
        self.assertEqual((item["points_tier"]["1"], item["bullets"][0], len(item["bullets"])), (["Uno."], "Uno.", 4))
        self.call("put", "/api/profile/items/projects/proj_transit/bullet", {"old": "missing", "new": "x"}, 404)

    def test_groups(self):
        self.call("put", "/api/profile/groups/skills", {"name": "Backend And Data", "old_name": "backend_and_data", "entries": ["Redis", "Redis", ""]})
        groups = self.call("put", "/api/profile/groups/skills", {"name": "Languages", "old_name": "programming", "entries": ["C++"]})
        self.assertEqual(list(groups)[0], "Languages")
        self.assertNotIn("programming", groups)
        self.call("put", "/api/profile/groups/skills", {"name": "languages", "old_name": "machine_learning", "entries": []}, 400)
        self.assertNotIn("Languages", self.call("delete", "/api/profile/groups/skills?name=languages"))
        self.call("delete", "/api/profile/groups/skills?name=languages", status=404)

    def test_undo(self):
        self.call("post", "/api/profile/reset")
        self.assertEqual(self.call("get", "/api/profile")["projects"], [])
        version = self.call("get", "/api/profile/versions")[0]
        self.assertEqual(version["reason"], "Started a new vault")
        self.assertEqual(self.call("post", f"/api/profile/versions/{version['id']}/restore")["personal_info"]["name"], "Maya Fernandes")
        self.call("post", "/api/profile/versions/999999/restore", status=404)

    def test_personal_info_accepts_known_fields_only(self):
        info = self.call("put", "/api/profile/personal_info", {"name": "Ana", "website": "ana.dev", "admin": "x"})
        self.assertEqual((info["name"], info["website"], "admin" in info), ("Ana", "ana.dev", False))

    def test_legacy_vault_is_upgraded_without_losing_bullets(self):
        data = ProfileManager._normalise({"projects": [{"title": "A", "bullets": list("abcde")}], "awards_medals": [{"title": "B"}]})
        self.assertEqual(data["projects"][0]["bullets"], list("abcde"))
        self.assertTrue(data["awards_medals"][0]["id"])


class ResumeTests(AppTest):
    def test_tailoring_reads_the_job(self):
        result = self.tailor(role="Backend Engineer", company="C & D", job_text=JOB)
        self.assertIn("kafka", result["score"]["matched_keywords"])
        self.assertTrue(result["resume"]["awards_medals"])

    def test_chosen_ids_keep_their_order(self):
        ids = ["proj_reviews", "proj_transit"]
        resume = self.tailor(project_ids=ids, experience_ids=[], tiers={"proj_transit": "1"}, skill_groups=["cloud_and_tools"])["resume"]
        self.assertEqual([p["id"] for p in resume["projects"]], ids)
        self.assertEqual((resume["experiences"], len(resume["projects"][1]["bullets"]), len(resume["skills"])), ([], 1, 1))

    def test_custom_wording_does_not_touch_the_vault(self):
        resume = self.tailor(project_ids=["proj_transit"], bullets={"proj_transit": ["Mine.", "Two."]}, tiers={"proj_transit": "1"})["resume"]
        self.assertEqual(resume["projects"][0]["bullets"], ["Mine."])
        self.assertNotIn("Mine.", json.dumps(self.call("get", "/api/profile")))

    def test_auto_fit_gives_one_page_and_overlong_pdf_is_refused(self):
        for n in range(6):
            self.call("post", "/api/profile/items/projects", {"title": f"P{n}", "bullets": ["Built " + "a long description of the work " * 8] * 3})
        ids = [p["id"] for p in self.call("get", "/api/profile")["projects"]]
        long = self.tailor(project_ids=ids, tiers={i: "3" for i in ids})
        self.assertFalse(long["fit"]["fits"])
        self.assertIn("longer than one page", self.call("post", "/api/resume/pdf", {"resume": long["resume"]}, 409)["detail"])
        fitted = self.tailor(project_ids=ids, tiers={i: "3" for i in ids}, auto_fit=True)
        self.assertTrue(fitted["fit"]["fits"] and fitted["changes"])
        pdf = self.call("post", "/api/resume/pdf", {"resume": fitted["resume"]})
        self.assertEqual(len(re.findall(rb"/Type /Page\b", pdf.content)), 1)

    def test_html_is_escaped(self):
        self.call("post", "/api/profile/items/projects", {"title": "<script>alert(1)</script> C & D", "bullets": ["<img src=x onerror=alert(1)> <b>ok</b>"]})
        page = self.tailor(role="<script>x</script>")["html"]
        self.assertNotIn("<script", page)
        self.assertNotIn("<img", page)
        self.assertIn("<b>ok</b>", page)

    def test_latex_escaping(self):
        self.call("put", "/api/profile/personal_info", {"name": "A_B & C"})
        self.call("post", "/api/profile/items/projects", {"title": "R&D {x}", "bullets": ["Cut 5% of $3 → #1 ~x^2 \\ a_b <b>R&D</b>"]})
        resume = self.tailor(project_ids=[self.call("get", "/api/profile")["projects"][0]["id"]])["resume"]
        tex = self.call("post", "/api/resume/tex", {"resume": resume}).text
        for expected in (r"A\_B \& C", r"R\&D \{x\}", r"5\% of \$3 -\textgreater{} \#1 \textasciitilde{}x\textasciicircum{}2 \textbackslash{} a\_b \textbf{R\&D}"):
            self.assertIn(expected, tex)
        self.assertEqual(tex.count(r"\begin{itemize}"), tex.count(r"\end{itemize}"))
        self.assertNotRegex(tex, r"\\begin\{itemize\}\s*\\end\{itemize\}")

    def test_categories(self):
        for value, expected in [("ai", "ai_ml"), ("Data Science", "ds"), ("full_stack", "full_stack"), ("auto", None), ("", None)]:
            self.assertEqual(resolve_category(value), expected, value)
        self.assertIsNone(detect_category("Email coordinator", "Write HTML emails"))
        self.assertEqual(self.tailor(category="finance", role="Software Engineer")["resume"]["category"], "finance")

    def test_job_analysis(self):
        result = self.call("post", "/api/job/analyse", {"job_text": JOB, "role": "Engineer"})
        self.assertIn("kafka", result["matched_skills"])
        self.assertEqual(self.call("post", "/api/job/analyse", {"job_text": ""})["match_rate"], None)


class TrackerTests(AppTest):
    def test_saving_twice_updates_one_card_and_keeps_its_stage(self):
        first = self.call("post", "/api/tracker", {"company": "Contoso", "role": "Engineer", "stage": "Interview", "notes": "Call Sam"})
        resume = self.tailor(role="Engineer")["resume"]
        second = self.call("post", "/api/tracker", {"company": " contoso", "role": "ENGINEER", "resume": resume, "cover_letter": "<p>Hello</p>"})
        self.assertEqual((first["id"], second["created"]), (second["id"], False))
        card = second["board"]["Interview"][0]
        self.assertEqual((card["notes"], card["has_resume"], card["has_cover_letter"]), ("Call Sam", True, True))
        self.assertGreater(card["ats_score"], 0)
        self.assertIn("Maya Fernandes", self.call("get", f"/api/tracker/{first['id']}/resume").text)
        self.assertIn("Hello", self.call("get", f"/api/tracker/{first['id']}/cover_letter").text)

    def test_moves_and_metrics(self):
        app_id = self.call("post", "/api/tracker", {"company": "A", "role": "B"})["id"]
        self.call("post", "/api/tracker", {"company": "C", "role": "D", "stage": "Wishlist"})
        self.call("patch", f"/api/tracker/{app_id}", {"stage": "Interview"})
        result = self.call("patch", f"/api/tracker/{app_id}", {"stage": "Rejected"})
        self.assertEqual((result["metrics"]["sent"], result["metrics"]["interview_rate"]), (1, 100))
        self.call("patch", f"/api/tracker/{app_id}", {"stage": "Nope"}, 400)
        self.call("patch", "/api/tracker/none", {"stage": "Offer"}, 404)
        self.call("delete", f"/api/tracker/{app_id}")
        self.call("post", "/api/tracker", {"company": " ", "role": "x"}, 400)

    def test_old_database_is_upgraded(self):
        import sqlite3
        path = os.path.join(tempfile.mkdtemp(), "old.db")
        conn = sqlite3.connect(path)
        conn.execute("CREATE TABLE job_applications (id TEXT PRIMARY KEY, company TEXT NOT NULL, role TEXT NOT NULL, stage TEXT NOT NULL DEFAULT 'Applied', "
                     "jd_snapshot TEXT, jd_parsed_json TEXT, resume_version_id TEXT, cover_letter_text TEXT, ats_score REAL DEFAULT 0, notes TEXT, "
                     "next_action_date TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)")
        conn.execute("INSERT INTO job_applications (id, company, role, created_at, updated_at) VALUES ('old', 'A', 'B', '', '')")
        conn.commit()
        conn.close()
        old = Database(path)
        old.save_application({"resume_json": "{}"}, "old")
        self.assertEqual(old.get_application("old")["resume_json"], "{}")


class CoverLetterTests(AppTest):
    def test_letter_uses_this_vault_only(self):
        html = self.call("post", "/api/cover_letter", {"company": "Contoso", "role": "Engineer", "job_text": JOB})["html"]
        self.assertIn("Maya Fernandes", html)
        for other in ("Debanjan", "BITS", "Shell", "Hackathon"):
            self.assertNotIn(other, html)

    def test_no_personal_details_in_the_source(self):
        pattern = re.compile(r"\+91[ \d]{8,}|[\w.]+@(?:gmail|goa\.bits)|BITS Pilani|debanjan-kakati-\w+", re.IGNORECASE)
        for folder in ("agent", "templates", "static", "skill"):
            for path, _, names in os.walk(os.path.join(ROOT, folder)):
                for name in (n for n in names if n.endswith((".py", ".html", ".js", ".css", ".json", ".md"))):
                    with open(os.path.join(path, name), encoding="utf-8") as handle:
                        self.assertIsNone(pattern.search(handle.read()), os.path.join(path, name))


class AiTests(AppTest):
    """A provider is configured, and its HTTP call is replaced."""

    def setUp(self):
        super().setUp()
        self.reply = ""
        with server.db._connect() as conn:
            conn.execute("DELETE FROM ai_cache")

        def post(url, payload, headers, timeout=60):
            self.sent = (url, payload, headers)
            if isinstance(self.reply, Exception):
                raise self.reply
            return {"content": [{"type": "thinking", "thinking": "..."}, {"type": "text", "text": self.reply}], "usage": {"input_tokens": 1, "output_tokens": 2}}

        patcher = mock.patch.object(llm_router.LLMRouter, "_post", staticmethod(post))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.call("post", "/api/settings", {"llm_provider": "anthropic", "anthropic_api_key": "test-key"})

    def test_plan_is_used_and_invented_figures_are_dropped(self):
        self.reply = json.dumps({"reasoning": "Because.", "selected_project_ids": ["proj_reviews", "made_up", "proj_transit"],
                                 "project_bullets": {"proj_reviews": ["Built reviews and grew sales 900%."], "proj_transit": ["Built the forecaster."]}})
        resume = self.tailor(role="Engineer", job_text=JOB, use_ai=True)["resume"]
        self.assertEqual([p["id"] for p in resume["projects"]], ["proj_reviews", "proj_transit"])
        self.assertNotIn("900", json.dumps(resume["projects"]))
        self.assertIn("900%", " ".join(resume["notes"]))
        self.assertEqual(resume["projects"][1]["bullets"], ["Built the forecaster."])

    def test_failure_falls_back_and_says_why(self):
        self.reply = urllib.error.HTTPError("", 401, "", {}, None)
        result = self.tailor(role="Engineer", use_ai=True)
        self.assertIn("rejected the API key", result["ai_error"])
        self.assertTrue(result["resume"]["projects"])
        letter = self.call("post", "/api/cover_letter", {"company": "A", "role": "B"})
        self.assertEqual(letter["source"], "draft")

    def test_malformed_replies_do_not_break_anything(self):
        for reply in ("nonsense", "[]", '{"selected_project_ids": "x", "project_bullets": [1], "project_points": 3, "paragraphs": "x"}'):
            self.reply = reply
            self.tailor(role=f"Engineer {reply[:3]}", use_ai=True)
            self.call("post", "/api/cover_letter", {"company": "A", "role": reply[:3]})
            self.call("post", "/api/job/analyse", {"job_text": JOB + reply})

    def test_bullet_rewrite(self):
        self.reply = "Cut costs by 30%."
        self.assertEqual(self.call("post", "/api/bullet/improve", {"bullet": "Cut costs."})["improved"], "")
        self.reply = "Reduced costs by 30%."
        self.assertEqual(self.call("post", "/api/bullet/improve", {"bullet": "Cut costs 30%."})["improved"], "Reduced costs by 30%.")

    def test_keys_are_never_returned(self):
        self.assertNotIn("test-key", json.dumps(self.call("get", "/api/settings")))
        self.assertTrue(self.call("get", "/api/settings")["has_key"]["anthropic"])
        self.assertFalse(self.call("post", "/api/settings", {"clear": ["anthropic"]})["has_key"]["anthropic"])
        self.call("post", "/api/settings", {"ollama_endpoint": "file:///etc/passwd"}, 400)

    def test_without_a_provider(self):
        self.call("post", "/api/settings", {"clear": ["anthropic"]})
        self.assertIn("Settings", self.call("post", "/api/bullet/improve", {"bullet": "x"})["message"])


class GitHubTests(AppTest):
    REPO = {"name": "bus-times", "html_url": "https://github.com/maya/bus-times", "description": "Live bus <times>.", "language": "Go", "topics": []}

    def test_usernames(self):
        for value in ("https://github.com/maya/", "github.com/maya", "@maya", " maya "):
            self.assertEqual(username_from(value), "maya")
        for value in ("", "a/../b c", "x?y"):
            with self.assertRaises(GitHubError):
                username_from(value.replace("a/../b c", "a b"))

    def test_import_states_only_facts(self):
        with mock.patch.object(server.github, "_get", return_value=self.REPO):
            project = self.call("post", "/api/github/import", {"repo": "bus-times"})
        self.assertEqual(project["bullets"], ["Built Bus Times in <b>Go</b>: Live bus &lt;times&gt;."])
        self.assertFalse(any(map(is_template_bullet, project["bullets"])))
        with mock.patch.object(server.github, "_get", return_value=[self.REPO]):
            self.assertTrue(self.call("get", "/api/github/repos")["repos"][0]["imported"])

    def test_errors_reach_the_person(self):
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.HTTPError("", 403, "", {}, None)):
            self.assertIn("hourly limit", self.call("get", "/api/github/repos?username=maya", status=400)["detail"])


class PageTests(AppTest):
    def test_index_and_every_file_it_loads(self):
        html = self.call("get", "/").text
        for path in re.findall(r'(?:src|href)="(/static/[^"?]+)', html):
            self.call("get", path)


if __name__ == "__main__":
    unittest.main()
