"""python3 -m unittest discover tests"""
import importlib.util
import json
import os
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
        self.assertEqual(scan_text("phi-in-logs", "a.py", code), {(1, "patient field in log"), (3, "cleaned by mask, check it"), (4, "patient field in error")})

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
        # The bare number in the HL7 line might not be a phone, so it's reported and left for a person.
        left = json.loads(run("synthetic-test-data/scripts/scan.py", self.app, "--json"))
        self.assertEqual([(f["file"], f["line"]) for f in left], [("fixtures/lab-message.txt", 3)])
        before = json.loads((APP / "fixtures/patients.json").read_text())
        after = json.loads((self.app / "fixtures/patients.json").read_text())
        self.assertEqual((before[0], before[2]), (after[0], after[2]))
        self.assertTrue(all(before[1][k] != after[1][k] for k in ("name", "dob", "ssn", "mrn", "phone", "email")))

    def test_same_value_gets_the_same_fake(self):
        for name in ("a.json", "b.json"):
            (self.folder / name).write_text('{"mrn": "77000111", "email": "q@clinic.internal"}')
        run("synthetic-test-data/scripts/replace.py", self.folder, "--write")
        self.assertEqual((self.folder / "a.json").read_text(), (self.folder / "b.json").read_text())


SCANNERS = ["baa-vendor-check", "phi-in-logs", "synthetic-test-data", "tracking-pixel-check"]
TEST_DATA = "synthetic-test-data/scripts/"


class Robust(unittest.TestCase):
    """Problems found in an independent review. Each one failed before it was fixed."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)

    def put(self, name, content):
        path = self.folder / name
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
        return path

    def try_run(self, script, *args, timeout=10):
        return subprocess.run([sys.executable, ROOT / "skills" / script, *map(str, args)], capture_output=True, text=True, timeout=timeout)

    def replaced(self, name, content):
        path = self.put(name, content)
        self.try_run(TEST_DATA + "replace.py", path, "--write")
        return path.read_bytes()

    # 1. replace.py must never damage a file
    def test_unquoted_numbers_stay_valid_json(self):
        data = json.loads(self.replaced("a.json", '{"id": 4155551234, "rate": 212.5551234, "phone": 9195550247, "mrn": 48213077, "ssn": 1.5}'))
        self.assertEqual((data["id"], data["rate"], data["mrn"], data["ssn"]), (4155551234, 212.5551234, 48213077, 1.5))
        self.assertRegex(str(data["phone"]), r"^\d{3}55501\d\d$")

    def test_bare_ten_digit_ids_are_kept(self):
        self.assertIn(b"4155551234", self.replaced("a.csv", "order,email\n4155551234,q@clinic.internal\n"))
        self.assertIn(b"4155551234", self.replaced("a.sql", "INSERT INTO t VALUES (4155551234, 'q@clinic.internal');\n"))

    def test_escaped_quotes_leave_nothing_behind(self):
        raw = self.replaced("a.json", r'{"mrn": "X-1", "name": "Marlowe \"Quill\" Feather", "last_name": "O\\"}')
        self.assertNotIn(b"Feather", raw)
        self.assertRegex(json.loads(raw)["name"], r"^Demo Patient \d+$")
        self.assertNotIn(b"Feather", self.replaced("a.csv", 'name,id\n"Marlowe ""Quill"" Feather",7\n'))
        self.assertNotIn(b"Feather", self.replaced("a.yaml", "mrn: X-1\nname: 'Marlowe ''Quill'' Feather'\n"))

    def test_text_that_is_not_utf8_is_refused(self):
        original = '{"name": "Zoë", "mrn": "48213077"}'.encode("latin-1")
        path = self.put("a.json", original)
        result = self.try_run(TEST_DATA + "replace.py", path, "--write")
        self.assertEqual(path.read_bytes(), original)
        self.assertIn("not changed", result.stdout + result.stderr)

    def test_line_endings_and_odd_characters_are_kept(self):
        raw = self.replaced("a.json", '\r\n{"mrn": "48213077",\r\n"note": "a\u2028b"}\r\n')
        self.assertEqual(raw, '\r\n{"mrn": "DEMO-MRN-0001",\r\n"note": "a\u2028b"}\r\n'.encode())

    def test_json_that_would_not_parse_is_not_written(self):
        original = b'{"mrn": "48213077", }'
        path = self.put("a.json", original)
        result = self.try_run(TEST_DATA + "replace.py", path, "--write")
        self.assertEqual(path.read_bytes(), original)
        self.assertIn("not changed", result.stdout + result.stderr)

    # 2 and 3. Time must grow with the size of the file, not its square
    def test_long_lines_finish_quickly(self):
        blob = "QWxhZGRpbjpvcGVuU2VzYW1l" * 10_000
        self.put("blob.json", json.dumps({"photo": blob}))
        self.put("blob.txt", blob)
        self.put("blob.yaml", f"photo: {blob}\n")
        self.put("min.js", "log(a);track(b.email);" * 15_000)
        self.put("page.html", "<!-- /* " * 40_000)
        for skill in SCANNERS:
            self.try_run(f"{skill}/scripts/scan.py", self.folder, timeout=10)

    # 4. Unquoted YAML and FHIR names
    def test_unquoted_yaml(self):
        text = "- name: Marlowe Quillfeather # note\n  dob: 1974-08-23\n  phone: 919-555-0247\n- name: Demo Patient 2\n  dob: 1980-01-01\n"
        self.assertEqual(scan_text("synthetic-test-data", "a.yaml", text), {(1, "name"), (2, "date of birth"), (3, "phone")})
        self.assertEqual(self.replaced("b.yaml", text).count(b"# note"), 1)
        self.assertEqual(scan_text("synthetic-test-data", "c.yaml", "mrn: DEMO-1\ngiven:\n  - Marlowe\nfamily: [Quillfeather]\n"), {(3, "name"), (4, "name")})
        one_line = "- {id: 7, name: Marlowe Quillfeather, phone: 9195550247}\n"
        self.assertEqual(scan_text("synthetic-test-data", "d.yaml", one_line), {(1, "name"), (1, "phone")})

    def test_fhir_names(self):
        patient = {"resourceType": "Patient", "name": [{"family": "Quillfeather", "given": ["Marlowe", "Demo"]}], "telecom": [{"system": "phone", "value": "9195550247"}]}
        compact = scan_text("synthetic-test-data", "a.json", json.dumps(patient))
        self.assertEqual(compact, {(1, "name"), (1, "phone")})
        raw = self.replaced("b.json", json.dumps(patient, indent=1))
        for value in (b"Quillfeather", b"Marlowe", b"9195550247"):
            self.assertNotIn(value, raw)

    # 5. Logins inside addresses
    def test_addresses_with_a_login(self):
        code = '\n'.join([
            'DSN = "https://0123abcd@o1.ingest.sentry.io/42"',
            'A = "https://svc.account:hunter2@api.vendor.com/v1"',
            'B = "https://svc.account:hun/ter2@api.vendor.com/v1"',
        ])
        self.put("a.py", code)
        output = self.try_run("baa-vendor-check/scripts/scan.py", self.folder).stdout
        for secret in ("0123abcd", "svc", "hunter2", "ter2"):
            self.assertNotIn(secret, output)
        self.assertIn("a.py:1  address: o1.ingest.sentry.io", output)
        self.assertIn("a.py:2  address: api.vendor.com", output)
        self.assertIn("a.py:3  ", output)

    # 6. Files that can't be read
    @unittest.skipIf(not hasattr(os, "geteuid") or os.geteuid() == 0, "needs a normal user")
    def test_unreadable_files_are_skipped_and_named(self):
        for name in ("a.js", "a.json", "a.html"):
            self.put(name, "x").chmod(0)
        (self.folder / "locked").mkdir(mode=0)
        self.addCleanup((self.folder / "locked").chmod, 0o700)
        for skill in SCANNERS:
            result = self.try_run(f"{skill}/scripts/scan.py", self.folder)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("skipped, can't read: a.", result.stderr)
            self.assertIn("skipped, can't read: locked", result.stderr)

    # 7. A cleaning function is a claim to check, not proof
    def test_cleaning_functions_are_listed(self):
        found = scan_text("phi-in-logs", "a.js", "logger.info(hashtags(patient.name));\nlogger.info(redact(x.dob), x.email);")
        self.assertEqual(found, {(1, "cleaned by hashtags, check it"), (2, "cleaned by redact, check it"), (2, "patient field in log")})

    # 8. Fake values
    def test_real_names_that_contain_a_fake_word(self):
        found = scan_text("synthetic-test-data", "a.json", '{"mrn": "DEMO-1",\n"last_name": "Testa",\n"first_name": "Test"}')
        self.assertEqual(found, {(2, "name")})

    def test_fake_phones_do_not_repeat(self):
        rows = [{"phone": f"919-555-{n}", "email": f"p{n}@clinic.internal"} for n in range(2000, 2350)]
        rows.append({"phone": "(201) 555-0101", "email": "demo.1@example.com"})
        after = json.loads(self.replaced("a.json", json.dumps(rows)))
        for key in ("phone", "email"):
            self.assertEqual(len({row[key] for row in after}), len(rows))
        self.assertTrue(all(re.search(r"555-01\d\d$", row["phone"]) for row in after))

    # 9. File names
    def test_control_characters_in_file_names_are_not_printed(self):
        name = "evil\x1b[31m\nfake.js:1"
        self.put(name + ".js", "logger.info(p.email); fetch(config.url)")
        self.put(name + ".json", '{"email": "q@clinic.internal"}')
        self.put(name + ".html", '<input type="password"><script src="https://www.clarity.ms/tag/x"></script>')
        for script in [f"{s}/scripts/scan.py" for s in SCANNERS] + [TEST_DATA + "replace.py"]:
            output = self.try_run(script, self.folder).stdout
            self.assertIn("evil", output)
            self.assertNotIn("\x1b", output)
            self.assertFalse(any(line.startswith("fake.js") for line in output.splitlines()))

    def test_shared_code_is_the_same_in_every_scanner(self):
        blocks = {re.search(r"# --- shared.*?# --- end shared", (ROOT / "skills" / s / "scripts/scan.py").read_text(), re.S).group() for s in SCANNERS}
        self.assertEqual(len(blocks), 1)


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
            self.assertLessEqual(modules, {"bisect", "functools", "json", "os", "pathlib", "re", "scan", "sys", "typing"}, script)


if __name__ == "__main__":
    unittest.main()
