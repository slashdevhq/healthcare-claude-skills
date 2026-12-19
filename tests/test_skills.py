"""python3 -m unittest discover tests"""
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from score import APP, ROOT, SKILLS, run_scripts, score

EXPECTED = json.loads((ROOT / "tests" / "expected.json").read_text())


def run(script, *args):
    return subprocess.run([sys.executable, ROOT / "skills" / script, *map(str, args)], capture_output=True, text=True, check=True).stdout


def scan_text(skill, name, text):
    """Findings for one small file, as {(line, type)}."""
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / name).write_text(text)
        return {(f["line"], f["type"]) for f in json.loads(run(f"{skill}/scripts/scan.py", folder, "--json"))}


class SampleApp(unittest.TestCase):
    def test_expected_file_is_up_to_date(self):
        spec = importlib.util.spec_from_file_location("make_expected", ROOT / "scripts" / "make_expected.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module.locate(module.PLANTED, "problem"), EXPECTED["planted"])
        self.assertEqual(module.locate(module.SAFE, "why_safe"), EXPECTED["safe_lookalikes"])

    def test_scripts_never_print_a_value(self):
        values = ["Quillfeather", "1974-08-23", "219-00-4471", "48213077", "555-0247", "harborpoint", "Brackenshaw", "555-0382", "9195550419"]
        for skill in SKILLS:
            if (ROOT / "skills" / skill / "scripts" / "scan.py").exists():
                for flags in ([], ["--json"]):
                    output = run(f"{skill}/scripts/scan.py", APP, *flags)
                    for value in values:
                        self.assertNotIn(value, output)
        output = run("synthetic-test-data/scripts/replace.py", APP)
        for value in values:
            self.assertNotIn(value, output)

    def test_readme_tables_match_the_score(self):
        readme = (ROOT / "README.md").read_text()
        findings, covered = run_scripts()
        saved = json.loads((ROOT / "tests" / "judged_findings.json").read_text())["findings"]
        for marker, results in (("scripts", score(findings, EXPECTED, covered)), ("skills", score(saved, EXPECTED, SKILLS))):
            table = re.search(rf"<!-- results:{marker} -->(.*?)<!-- /results:{marker} -->", readme, re.S).group(1)
            rows = re.findall(r"^\| `([\w-]+)` \| (\d+) \| (\d+) \| (\d+) \| (\d+) \|$", table, re.M)
            expected = [(s, len(c) + len(m), len(c), len(m), len(x)) for s, (c, m, x) in results.items()]
            self.assertEqual([(s, *map(int, n)) for s, *n in rows], expected)
            total = re.search(r"^\| \*\*Total\*\* \| (\d+) \| (\d+) \| (\d+) \| (\d+) \|$", table, re.M)
            self.assertEqual(tuple(map(int, total.groups())), tuple(sum(r[i] for r in expected) for i in range(1, 5)))


class Scoring(unittest.TestCase):
    def test_counts_caught_missed_and_false_alarms(self):
        planted = [{"skill": "a", "file": "x", "line": 1}, {"skill": "a", "file": "x", "line": 2}]
        found = [{"skill": "a", "file": "x", "line": 1}, {"skill": "a", "file": "x", "line": 3}, {"skill": "b", "file": "x", "line": 2}]
        result = score(found, {"planted": planted}, ["a", "b"])
        self.assertEqual(result["a"], ([("x", 1)], [("x", 2)], [("x", 3)]))
        self.assertEqual(result["b"], ([], [], [("x", 2)]))


class Scripts(unittest.TestCase):
    """Cases that are not in the sample app."""

    def test_phi_in_logs(self):
        code = '\n'.join([
            'logger.info(f"seen {patient.dob}")',
            'logger.info("ssn missing")',
            'print(mask(patient.ssn))',
            'raise ValueError(f"bad {record.mrn}")',
            '# print(patient.email)',
            'log.info("opened %s", file.name)',
        ])
        self.assertEqual(scan_text("phi-in-logs", "a.py", code), {(1, "patient field in log"), (4, "patient field in error")})

    def test_baa_vendor_check(self):
        code = 'import boto3\nimport json\n# https://docs.vendor.com\nURL = "https://api.vendor.com/v1"\nLOCAL = "http://localhost:80"\n'
        self.assertEqual(scan_text("baa-vendor-check", "a.py", code), {(1, "SDK: AWS"), (4, "address: api.vendor.com")})

    def test_tracking_pixel_check(self):
        tag = '<script src="https://connect.facebook.net/en_US/fbevents.js"></script>'
        self.assertEqual(scan_text("tracking-pixel-check", "about.html", tag), set())
        self.assertEqual(scan_text("tracking-pixel-check", "about.html", tag + '\n<input type="password">'), {(1, "Meta pixel")})
        self.assertEqual(scan_text("tracking-pixel-check", "book.html", f"<!-- {tag} -->"), set())

    def test_synthetic_test_data_reads_csv_columns(self):
        table = "id,last_name,dob,email\n1,Demo,1980-01-01,a@example.com\n2,Thistlewood,1981-05-06,a@example.com\n"
        self.assertEqual(scan_text("synthetic-test-data", "a.csv", table), {(3, "name"), (3, "date of birth")})

    def test_product_names_are_not_patients(self):
        self.assertEqual(scan_text("synthetic-test-data", "a.json", '{"name": "Blue chair", "price": 4}'), set())


class Replace(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)
        self.app = self.folder / "app"
        shutil.copytree(APP, self.app)

    def test_preview_changes_nothing(self):
        run("synthetic-test-data/scripts/replace.py", self.app)
        for path in APP.rglob("*"):
            if path.is_file():
                self.assertEqual(path.read_bytes(), (self.app / path.relative_to(APP)).read_bytes())

    def test_write_clears_the_findings_and_keeps_the_rest(self):
        run("synthetic-test-data/scripts/replace.py", self.app, "--write")
        self.assertEqual(json.loads(run("synthetic-test-data/scripts/scan.py", self.app, "--json")), [])
        before = json.loads((APP / "fixtures/patients.json").read_text())
        after = json.loads((self.app / "fixtures/patients.json").read_text())
        self.assertEqual((before[0], before[2]), (after[0], after[2]))
        self.assertTrue(all(before[1][k] != after[1][k] for k in ("name", "dob", "ssn", "mrn", "phone", "email")))

    def test_same_value_gets_the_same_fake(self):
        for name in ("a.json", "b.json"):
            (self.folder / name).write_text('{"mrn": "77000111", "email": "q@clinic.internal"}')
        run("synthetic-test-data/scripts/replace.py", self.folder, "--write")
        self.assertEqual((self.folder / "a.json").read_text(), (self.folder / "b.json").read_text())


class SkillFiles(unittest.TestCase):
    ALLOWED = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}

    def test_frontmatter(self):
        self.assertEqual(len(SKILLS), 6)
        for skill in SKILLS:
            text = (ROOT / "skills" / skill / "SKILL.md").read_text()
            head = re.match(r"---\n(.*?)\n---\n", text, re.S).group(1)
            fields = dict(line.split(": ", 1) for line in head.splitlines())
            self.assertLessEqual(set(fields), self.ALLOWED)
            self.assertEqual(fields["name"], skill)
            self.assertIn("Use when", fields["description"])
            self.assertLessEqual(len(fields["description"]), 1024)
            self.assertNotRegex(fields["description"], r"[<>]|: ")
            self.assertIn("Never print, quote or repeat a value you find", text)
            self.assertIn("not to paste real patient data", text)

    def test_scripts_cannot_reach_the_network(self):
        for script in (ROOT / "skills").rglob("*.py"):
            modules = set(re.findall(r"^(?:import|from) (\w+)", script.read_text(), re.M))
            self.assertLessEqual(modules, {"csv", "json", "re", "sys", "pathlib", "scan"}, script)


if __name__ == "__main__":
    unittest.main()
