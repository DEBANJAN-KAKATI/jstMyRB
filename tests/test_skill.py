"""The packaged skill, run the way an agent runs it: as a command, from another folder."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, "skill", "jstmyrb")
CLI = os.path.join(SKILL, "scripts", "jstmyrb.py")
sys.path[:0] = [os.path.join(SKILL, "scripts"), os.path.join(ROOT, "skill")]

import build_zip  # noqa: E402

from jstmyrb_core import ats, critic, layout, matching, planner, text, vault  # noqa: E402

SAMPLE = vault.load_json(os.path.join(SKILL, "examples", "sample-vault.json"))
JOB = os.path.join(SKILL, "examples", "sample-job.txt")


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def run_cli(self, *args, code=0):
        python = os.environ.get("SKILL_PYTHON", sys.executable)
        done = subprocess.run([python, CLI, *args], cwd=self.folder.name, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        return done.stdout + done.stderr

    def write(self, name, data):
        path = os.path.join(self.folder.name, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(data if isinstance(data, str) else json.dumps(data))
        return path

    def outputs(self):
        folder = os.path.join(self.folder.name, "resume-output")
        return {name.rsplit(".", 1)[1]: os.path.join(folder, name) for name in os.listdir(folder)}

    def test_full_workflow(self):
        self.run_cli("init", "--sample")
        self.run_cli("validate")
        ranking = json.loads(self.run_cli("rank", "--jd", JOB, "--role", "Backend Engineer", "--json"))
        self.assertTrue(ranking)
        self.run_cli("build", "--jd", JOB, "--role", "Backend Engineer", "--company", "Contoso", "--plan", os.path.join(SKILL, "examples", "sample-plan.json"))
        files = self.outputs()
        self.assertEqual(set(files), {"pdf", "html", "json"})
        with open(files["pdf"], "rb") as handle:
            pdf = handle.read()
        self.assertTrue(pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF"))
        self.assertEqual(len(re.findall(rb"/Type /Page\b", pdf)), 1)
        self.assertIn("/100", self.run_cli("score", files["json"], "--jd", JOB))

    def test_templates_pages_and_formats(self):
        self.run_cli("init", "--sample")
        for template in ("modern", "executive", "minimal", "banner"):
            self.run_cli("build", "--name", template, "--template", template, "--accent", "#1746d1", "--pages", "2")
        self.run_cli("build", "--accent", "blue", code=2)
        plan = self.write("plan.json", {"headline": "Engineer", "style": {"hidden": ["coursework"], "titles": {"projects": "Selected Work"}}})
        self.run_cli("build", "--name", "all", "--plan", plan, *(word for kind in ("docx", "txt", "md", "jsonresume") for word in ("--format", kind)))
        folder = os.path.join(self.folder.name, "resume-output")
        with open(os.path.join(folder, "all.txt"), encoding="utf-8") as handle:
            written = handle.read()
        self.assertIn("SELECTED WORK", written.upper())
        self.assertNotIn("COURSEWORK", written.upper())
        with zipfile.ZipFile(os.path.join(folder, "all.docx")) as packed:
            self.assertIn("word/document.xml", packed.namelist())

    def test_json_resume_import(self):
        path = self.write("resume.json", {"basics": {"name": "Sam Lee", "email": "sam@example.com"}, "work": [{"name": "Fabrikam", "position": "Engineer", "highlights": ["Built a billing service"]}]})
        self.run_cli("import", path)
        self.assertEqual(vault.load_json(os.path.join(self.folder.name, "career_vault.json"))["experiences"][0]["company"], "Fabrikam")
        self.run_cli("import", path, code=2)
        self.run_cli("build")

    def test_init_does_not_overwrite(self):
        path = self.write("career_vault.json", {"personal_info": {"name": "Keep me"}})
        self.run_cli("init", code=2)
        self.assertEqual(vault.load_json(path)["personal_info"]["name"], "Keep me")

    def test_blank_vault_is_reported(self):
        self.run_cli("init")
        self.assertIn("name", self.run_cli("validate", code=1))

    def test_missing_and_broken_vault(self):
        self.assertIn("init", self.run_cli("validate", code=2))
        self.write("career_vault.json", '{"projects": [,]}')
        self.assertIn("line 1", self.run_cli("validate", code=2))

    def test_invented_figures_are_refused(self):
        self.run_cli("init", "--sample")
        plan = self.write("plan.json", {"bullets": {"proj_transit": ["Cut delays by <b>87%</b> using Python."]}})
        self.assertIn("87%", self.run_cli("build", "--plan", plan, code=2))
        self.assertFalse(os.path.exists(os.path.join(self.folder.name, "resume-output")))

    def test_long_vault_is_trimmed_to_one_page(self):
        long = json.loads(json.dumps(SAMPLE))
        for item in [*long["experiences"], *long["projects"]]:
            item["points_tier"] = {}
            item["bullets"] = [f"Built part {n} " + "of a system that did a good deal of careful work " * 7 for n in (1, 2, 3)]
        self.write("career_vault.json", long)
        self.assertRegex(self.run_cli("build", "--name", "x"), "(?i)cut to")
        self.assertIn("one page", self.run_cli("build", "--name", "y", "--no-trim", code=2))

    def test_minimal_vault_letter_paper_and_other_scripts(self):
        self.write("career_vault.json", {"personal_info": {"name": "Zoë Müller 李"}, "projects": [{"title": "One <b>thing</b> & more", "bullets": ["Built a (bracketed) \\ path → ₹5"]}]})
        self.assertIn("李", self.run_cli("build", "--paper", "letter"))
        with open(self.outputs()["pdf"], "rb") as handle:
            self.assertIn(b"[0 0 612.0 792.0]", handle.read())


class PackageTests(unittest.TestCase):
    def test_zip_meets_the_rules_and_runs_when_unpacked(self):
        with tempfile.TemporaryDirectory() as folder:
            with zipfile.ZipFile(build_zip.build(folder)) as archive:
                self.assertEqual({name.split("/")[0] for name in archive.namelist()}, {"jstmyrb"})
                self.assertIn("jstmyrb/SKILL.md", archive.namelist())
                archive.extractall(folder)
            command = [sys.executable, os.path.join(folder, "jstmyrb", "scripts", "jstmyrb.py")]
            subprocess.run([*command, "init", "--sample"], cwd=folder, check=True, capture_output=True)
            subprocess.run([*command, "build"], cwd=folder, check=True, capture_output=True)
            self.assertEqual(len(os.listdir(os.path.join(folder, "resume-output"))), 3)

    def test_released_zip_is_up_to_date(self):
        version = build_zip.frontmatter(build_zip.collect()["SKILL.md"].decode("utf-8").replace("\r\n", "\n"))["version"]
        with zipfile.ZipFile(os.path.join(ROOT, "skill", "release", f"jstmyrb-{version}.zip")) as archive:
            packed = {name.split("/", 1)[1]: archive.read(name).replace(b"\r\n", b"\n") for name in archive.namelist()}
        self.assertEqual(packed, {name: data.replace(b"\r\n", b"\n") for name, data in build_zip.collect().items()}, "run python skill/build_zip.py")

    def test_problems_are_reported(self):
        files = build_zip.collect()
        self.assertEqual(build_zip.check(files), [])
        self.assertIn("only text files", " ".join(build_zip.check({**files, "logo.png": b"\x89"})))
        self.assertIn("version", " ".join(build_zip.check({**files, "SKILL.md": re.sub(rb"version: [\d.]+", b"version: one", files["SKILL.md"])})))


class CoreTests(unittest.TestCase):
    def test_terms_match_whole_words(self):
        for term, sentence, expected in [
            ("java", "Wrote JavaScript", False), ("c++", "Used C++17 and C++", True), ("c", "C, Python", True), ("c", "C++ and C#", False),
            ("k8s", "Ran Kubernetes", True), ("ml", "Wrote HTML", False), ("ai", "Sent email", False), ("node.js", "Node services", True),
        ]:
            self.assertEqual(text.contains_term(term, sentence), expected, (term, sentence))

    def test_numbers(self):
        self.assertEqual(text.new_numbers("Served 10k users", ["10,000 users"]), [])
        self.assertEqual(text.new_numbers("Grew 40% to 5", ["grew to 5"]), ["40%"])

    def test_rank_prefers_the_relevant_project(self):
        ranked = matching.rank("time series forecasting models in PyTorch", SAMPLE["projects"], ["pytorch", "forecasting"])
        self.assertEqual(ranked[0]["item"]["id"], "proj_transit")

    def test_critic(self):
        self.assertEqual(critic.critique("Responsible for reports")["score"], 0)
        self.assertEqual(critic.critique("Cut report time by 40% for 12 analysts by automating the exports with Python.")["score"], 100)

    def test_score_counts_skills_and_ignores_keywords_without_a_job(self):
        resume = planner.tailor(SAMPLE, "Kafka and Terraform", "Engineer")["resume"]
        with_job = ats.score(resume, ["kafka", "cobol"])
        self.assertEqual((with_job["matched_keywords"], with_job["missing_keywords"]), (["kafka"], ["cobol"]))
        self.assertIsNone(ats.score(resume)["breakdown"]["keywords"])

    def test_page_height_grows_with_content(self):
        resume = planner.tailor(SAMPLE)["resume"]
        self.assertLessEqual(layout.best_fit(resume).fill, 1)
        self.assertGreater(layout.Page(resume, 12, 1.4).fill, layout.Page(resume, 9, 1.1).fill)

    def test_unsafe_links_are_dropped(self):
        self.assertEqual(layout.safe_url("javascript:alert(1)"), "")
        self.assertEqual(layout.safe_url("github.com/x"), "https://github.com/x")

    def test_no_network_modules(self):
        for folder, _, names in os.walk(os.path.join(SKILL, "scripts")):
            for name in filter(lambda n: n.endswith(".py"), names):
                with open(os.path.join(folder, name), encoding="utf-8") as handle:
                    self.assertNotRegex(handle.read(), r"(?m)^\s*(?:import|from)\s+(?:urllib|http|socket|requests|subprocess|ftplib)")


if __name__ == "__main__":
    unittest.main()
