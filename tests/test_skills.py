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


SCANNERS = ["baa-vendor-check", "phi-in-logs", "synthetic-test-data", "tracking-pixel-check"]


class Robust(unittest.TestCase):
    """Problems found in an independent review. Each one failed before it was fixed."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)

    def put(self, name, content):
        path = self.folder / name
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
        return path

    def scan(self, skill, *args, timeout=10):
        script = ROOT / "skills" / skill / "scripts" / "scan.py"
        result = subprocess.run([sys.executable, script, self.folder, *args], capture_output=True, text=True, timeout=timeout)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result

    # Time must grow with the size of the file, not its square
    def test_long_lines_finish_quickly(self):
        blob = "QWxhZGRpbjpvcGVuU2VzYW1l" * 10_000
        self.put("blob.json", json.dumps({"photo": blob}))
        self.put("blob.txt", blob)
        self.put("blob.yaml", f"photo: {blob}\n")
        self.put("min.js", "log(a);track(b.email);" * 15_000)
        self.put("page.html", "<!-- /* " * 40_000)
        self.put("addresses.js", "https://a@" * 30_000 + "\n" + "https://a:b" * 30_000)
        for n, word in enumerate(("from", "import", "require(", "import(", "fetch(", "log", "raise x", "throw new", "name", "<input name")):
            for extension in ("js", "json", "yaml", "csv", "txt", "html"):
                self.put(f"spaces{n}.{extension}", word + " " * 50_000 + "!")
        for skill in SCANNERS:
            self.scan(skill, timeout=10)

    # Unquoted YAML and FHIR names
    def test_unquoted_yaml(self):
        text = "- name: Marlowe Quillfeather # note\n  dob: 1974-08-23\n  phone: 919-555-0247\n- name: Demo Patient 2\n  dob: 1980-01-01\n"
        self.assertEqual(scan_text("synthetic-test-data", "a.yaml", text), {(1, "name"), (2, "date of birth"), (3, "phone")})
        self.assertEqual(scan_text("synthetic-test-data", "c.yaml", "mrn: DEMO-1\ngiven:\n  - Marlowe\nfamily: [Quillfeather]\n"), {(3, "name"), (4, "name")})
        one_line = "- {id: 7, name: Marlowe Quillfeather, phone: 9195550247}\n"
        self.assertEqual(scan_text("synthetic-test-data", "d.yaml", one_line), {(1, "name"), (1, "phone")})

    def test_fhir_names(self):
        patient = {"resourceType": "Patient", "name": [{"family": "Quillfeather", "given": ["Marlowe", "Demo"]}], "telecom": [{"system": "phone", "value": "9195550247"}]}
        compact = scan_text("synthetic-test-data", "a.json", json.dumps(patient))
        self.assertEqual(compact, {(1, "name"), (1, "phone")})
        more = '{"resourceType": "Observation",\n"subject": {"display": "Marlowe Quillfeather"},\n"code": {"display": "Heart rate"},\n"_birthDate": {"extension": [{"valueDateTime": "1974-08-23T01:02:03Z"}]}}'
        self.assertEqual(scan_text("synthetic-test-data", "b.json", more), {(2, "name"), (4, "date of birth")})

    def test_compact_yaml(self):
        for text in ('- {"name":"Marlowe Quillfeather","dob":"1974-08-23"}', "{name:Marlowe Quillfeather,dob:1974-08-23}", "a: [{ name: Marlowe Quillfeather, dob: 1974-08-23 }]", "- { name: Marlowe Quillfeather, dob: 1974-08-23,"):
            self.assertEqual(scan_text("synthetic-test-data", "a.yaml", text + "\n"), {(1, "name"), (1, "date of birth")}, text)

    def test_fields_that_always_hold_a_name(self):
        for key in ("first_name", "lastName", "surname", "family", "middle", "maiden_name", "preferred", "patient_name", "emergency_contact_name"):
            self.assertEqual(scan_text("synthetic-test-data", "a.json", json.dumps({key: "Marlowe"})), {(1, "name")}, key)
            self.assertEqual(scan_text("synthetic-test-data", "a.csv", f"id,{key}\n1,Marlowe\n"), {(2, "name")}, key)

    def test_csv_product_names_are_not_patients(self):
        self.assertEqual(scan_text("synthetic-test-data", "a.csv", "sku,name,price\n1,Blue chair,4\n"), set())
        self.assertEqual(scan_text("synthetic-test-data", "b.csv", "name,dob\nMarlowe,1974-08-23\n"), {(2, "name"), (2, "date of birth")})

    def test_numbers_that_look_real(self):
        self.assertEqual(scan_text("synthetic-test-data", "a.json", '{"ssn": "912-34-5678"}'), {(1, "SSN")})
        self.assertEqual(scan_text("synthetic-test-data", "c.txt", "SSN219-12-4471"), {(1, "SSN")})
        for key in ("dob", "date_of_birth", "birthDate", "patient_dob"):
            self.assertEqual(scan_text("synthetic-test-data", "a.json", json.dumps({key: "1974-08-23"})), {(1, "date of birth")}, key)
        self.assertEqual(scan_text("synthetic-test-data", "b.json", r'{"note": "Call\n919-555-0247"}'), {(1, "phone")})

    # Logins inside addresses
    def test_addresses_with_a_login(self):
        code = '\n'.join([
            'DSN = "https://0123abcd@o1.ingest.sentry.io/42"',
            'A = "https://svc.account:hunter2@api.vendor.com/v1"',
            'B = "https://svc.account:hun/ter2@api.vendor.com/v1"',
        ])
        self.put("a.py", code)
        output = self.scan("baa-vendor-check").stdout
        for secret in ("0123abcd", "svc", "hunter2", "ter2"):
            self.assertNotIn(secret, output)
        self.assertIn("a.py:1  address with a login in it: o1.ingest.sentry.io", output)
        self.assertIn("a.py:2  address with a login in it: api.vendor.com", output)
        self.assertIn("a.py:3  address with a login in it\n", output)

    def test_no_part_of_a_password_is_printed(self):
        cases = {
            '"https://svc:p@ss.word1@api.vendor.com/v1"': ": api.vendor.com",
            '"https://svc.account:123/x@api.vendor.com"': "",
            '"https://hunter2.tok/en@api.vendor.com"': "",
            '"https://svc:p@ss.word1" + "@api.vendor.com"': "",
            '"https://svc:p@ss.word1/x@api.vendor.com"': "",
            "'https://svc.account:12\"x@api.vendor.com'": ": api.vendor.com",
            "`https://${user}:${pass}@api.vendor.com/v1`": ": api.vendor.com",
            '"https://svc.account:p@ss.word1 more@api.vendor.com"': "",
        }
        for address, host in cases.items():
            found = scan_text("baa-vendor-check", "a.js", f"const a = {address};")
            self.assertEqual(found, {(1, "address with a login in it" + host)}, address)

    # Files that can't be read
    @unittest.skipIf(not hasattr(os, "geteuid") or os.geteuid() == 0, "needs a normal user")
    def test_unreadable_files_are_skipped_and_named(self):
        for name in ("a.js", "a.json", "a.html"):
            self.put(name, "x").chmod(0)
        (self.folder / "locked").mkdir(mode=0)
        self.addCleanup((self.folder / "locked").chmod, 0o700)
        for skill in SCANNERS:
            result = self.scan(skill)
            self.assertIn("skipped, can't read: a.", result.stderr)
            self.assertIn("skipped, can't read: locked", result.stderr)

    # A cleaning function is a claim to check, not proof
    def test_cleaning_functions_are_listed(self):
        found = scan_text("phi-in-logs", "a.js", "logger.info(hashtags(patient.name));\nlogger.info(redact(x.dob), x.email);")
        self.assertEqual(found, {(1, "cleaned by hashtags, check it"), (2, "cleaned by redact, check it"), (2, "patient field in log")})

    # Fake values
    def test_real_names_that_contain_a_fake_word(self):
        found = scan_text("synthetic-test-data", "a.json", '{"mrn": "DEMO-1",\n"last_name": "Testa",\n"first_name": "Test"}')
        self.assertEqual(found, {(2, "name")})

    # File names
    def test_control_characters_in_file_names_are_not_printed(self):
        name = "evil\x1b[31m\nfake.js:1"
        self.put(name + ".js", "logger.info(p.email); fetch(config.url)")
        self.put(name + ".json", '{"email": "q@clinic.internal"}')
        self.put(name + ".html", '<input type="password"><script src="https://www.clarity.ms/tag/x"></script>')
        for skill in SCANNERS:
            output = self.scan(skill).stdout
            self.assertIn("evil", output)
            self.assertNotIn("\x1b", output)
            self.assertFalse(any(line.startswith("fake.js") for line in output.splitlines()))

    # An empty result must not read as an all-clear
    def test_zero_found_says_what_the_script_cannot_see(self):
        readme = (ROOT / "README.md").read_text()
        for skill in SCANNERS:
            last = self.scan(skill).stdout.strip().splitlines()[-1]
            self.assertRegex(last, r"^0 found\. This script can't see .+\.$")
            self.assertIn(last.removeprefix("0 found. This script can't see ").rstrip("."), readme)
            as_json = self.scan(skill, "--json")
            self.assertEqual(json.loads(as_json.stdout), [])
            self.assertIn("This script can't see", as_json.stderr)

    # People install the skills in .claude
    def test_installed_skills_are_not_scanned(self):
        shutil.copytree(APP, self.folder / ".claude" / "skills" / "x")
        for skill in SCANNERS:
            self.assertEqual(json.loads(self.scan(skill, "--json").stdout), [])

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


class NothingSkippedSilently(unittest.TestCase):
    """"0 found" for code that was never read would mislead people."""

    def run_scan(self, script, *args):
        return subprocess.run([sys.executable, script, *map(str, args)], capture_output=True, text=True)

    def test_every_script(self):
        scripts = sorted((Path(__file__).resolve().parent.parent / "skills").glob("*/scripts/scan.py"))
        self.assertEqual(len(scripts), 4)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder, "app")
            (root / "lib" / "vendor").mkdir(parents=True)
            (root / "a.js").write_text("let a = 1\n")
            (root / "link.js").symlink_to(root / "a.js")
            for script in scripts:
                two = self.run_scan(script, root, root)
                self.assertNotEqual(two.returncode, 0, script)
                self.assertNotIn("0 found", two.stdout)
                one = self.run_scan(script, root)
                said = one.stdout + one.stderr
                self.assertEqual(one.returncode, 0, said)
                self.assertIn("link.js", said)
                self.assertIn(str(Path("lib", "vendor")), said)


if __name__ == "__main__":
    unittest.main()
