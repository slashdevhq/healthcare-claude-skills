"""Compare findings with tests/expected.json: caught, missed and false alarms for each skill.

    python3 tests/score.py                      score the helper scripts (run now) and the saved skill run
    python3 tests/score.py --findings my.json   score your own run

my.json is a list of {"skill": ..., "file": ..., "line": ...}, with files relative to sample-app/.
The line has to match exactly. Several findings on one line count once.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "sample-app"
SKILLS = sorted(p.name for p in (ROOT / "skills").iterdir() if p.is_dir())


def key(finding):
    return finding["skill"], finding["file"], finding["line"]


def run_scripts():
    """Run every scan.py on the sample app. Returns the findings and the skills that have a script."""
    findings, covered = [], []
    for skill in SKILLS:
        script = ROOT / "skills" / skill / "scripts" / "scan.py"
        if script.exists():
            covered.append(skill)
            result = subprocess.run([sys.executable, script, APP, "--json"], capture_output=True, text=True, check=True)
            findings += json.loads(result.stdout)
    return findings, covered


def score(findings, expected, skills):
    """Return {skill: (caught, missed, false alarms)}, each a sorted list of (file, line)."""
    found = {key(f) for f in findings}
    planted = {key(p) for p in expected["planted"]}
    pick = lambda keys, skill: sorted(k[1:] for k in keys if k[0] == skill)
    return {s: (pick(found & planted, s), pick(planted - found, s), pick(found - planted, s)) for s in skills}


def show(title, results):
    print(f"\n{title}\n{'Skill':<24}{'Planted':>8}{'Caught':>8}{'Missed':>8}{'False alarms':>14}")
    totals = [0, 0, 0]
    for skill, parts in results.items():
        caught, missed, extra = map(len, parts)
        totals = [a + b for a, b in zip(totals, (caught, missed, extra))]
        print(f"{skill:<24}{caught + missed:>8}{caught:>8}{missed:>8}{extra:>14}")
    print(f"{'Total':<24}{totals[0] + totals[1]:>8}{totals[0]:>8}{totals[1]:>8}{totals[2]:>14}")
    for skill, (_, missed, extra) in results.items():
        for label, rows in (("missed", missed), ("false alarm", extra)):
            for file, line in rows:
                print(f"  {label}: {skill}  {file}:{line}")


def main():
    expected = json.loads((ROOT / "tests" / "expected.json").read_text())
    if "--findings" in sys.argv:
        path = sys.argv[sys.argv.index("--findings") + 1]
        show(f"Your run: {path}", score(json.loads(Path(path).read_text()), expected, SKILLS))
        return
    findings, covered = run_scripts()
    show("Helper scripts alone (run just now)", score(findings, expected, covered))
    saved = json.loads((ROOT / "tests" / "judged_findings.json").read_text())
    show("Full skills (saved run, one model, one time)", score(saved["findings"], expected, SKILLS))
    print("\n" + saved["about"])


if __name__ == "__main__":
    main()
