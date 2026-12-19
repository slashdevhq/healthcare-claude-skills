#!/usr/bin/env python3
"""Find test data that looks like a real patient.

    scan.py PATH [--json]

Reads data files (JSON, CSV, SQL, YAML, text, HL7). Prints file, line and type, never the value.
No network calls. "Looks real" means: not clearly fake by the rules in is_fake().
"""
import csv
import json
import re
import sys
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", "vendor", "dist", "build", ".next", ".venv", "venv", "__pycache__", "coverage"}
MAX_BYTES = 5_000_000


def walk(root, extensions):
    """Yield (relative path, text) for each matching file. Says so when it skips one."""
    root = Path(root)
    if not root.exists():
        sys.exit(f"No such path: {root}")
    paths = [root] if root.is_file() else sorted(root.rglob("*"))
    for path in paths:
        relative = path.relative_to(root) if path != root else Path(path.name)
        if not path.is_file() or path.is_symlink() or SKIP_DIRS & set(relative.parts):
            continue
        if path.suffix.lower() not in extensions or path.name.startswith(".env"):
            continue
        if path.stat().st_size > MAX_BYTES:
            print(f"skipped, too large: {relative}", file=sys.stderr)
            continue
        yield relative.as_posix(), path.read_text(encoding="utf-8", errors="replace")


def report(findings, as_json):
    """Print file, line and type. Never the value itself."""
    findings = sorted(findings, key=lambda f: (f["file"], f["line"], f["type"]))
    if as_json:
        print(json.dumps(findings, indent=2))
        return
    for f in findings:
        print(f"{f['file']}:{f['line']}  {f['type']}")
    print(f"{len(findings)} to check")


DATA = {".json", ".ndjson", ".jsonl", ".csv", ".tsv", ".sql", ".yaml", ".yml", ".txt", ".hl7", ".xml"}
NOT_FIXTURES = {"package.json", "package-lock.json", "composer.json", "tsconfig.json", "requirements.txt", "robots.txt"}

KEYS = {
    "name": r"(?:patient_?|full_?|first_?|last_?)?name|surname",
    "date of birth": r"dob|date_?of_?birth|birth_?date",
    "SSN": r"ssn|social_?security(?:_?number)?",
    "record number": r"mrn|medical_?record_?(?:number|no)",
    "phone": r"(?:home_?|cell_?|mobile_?)?phone(?:_?number)?|mobile",
    "email": r"e?mail(?:_?address)?",
    "address": r"(?:street_?|home_?)?address|street",
}
KEYED = re.compile(r"""["']?(?P<key>[A-Za-z_]+)["']?\s*:\s*(?P<quote>["'])(?P<value>.+?)(?P=quote)""")
SHAPES = {
    "SSN": re.compile(r"(?<![\d-])\d{3}-\d{2}-\d{4}(?![\d-])"),
    "phone": re.compile(r"(?<![\w-])(?:\+?1[ .-]?)?\(?[2-9]\d{2}\)?[ .-]?[2-9]\d{2}[ .-]?\d{4}(?![\w-])"),
    "email": re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
}


def key_type(key):
    return next((kind for kind, pattern in KEYS.items() if re.fullmatch(pattern, key, re.I)), None)


def is_fake(kind, value):
    value = value.strip()
    digits = re.sub(r"\D", "", value)
    if not value:
        return True
    if kind == "SSN":
        return digits[:3] in {"000", "666"} or digits[:1] == "9"
    if kind == "phone":
        return bool(re.search(r"55501\d\d$", digits))
    if kind == "email":
        return bool(re.search(r"@(?:.+\.)?example\.(?:com|net|org)$|\.(?:example|test|invalid|localhost)$", value, re.I))
    if kind == "date of birth":
        return bool(re.search(r"-01-01|^0?1/0?1/|^\d{4}0101$", value))
    return bool(re.search(r"demo|test|fake|sample|example|dummy", value, re.I))


def find(file, text):
    """Yield (line number, start, end, type) for each value that looks real."""
    has_patient_key = any(key_type(m["key"]) not in (None, "name", "address") for m in KEYED.finditer(text))
    is_table = file.lower().endswith((".csv", ".tsv"))
    columns = []
    for number, line in enumerate(text.splitlines(), 1):
        taken = []
        if is_table:
            cells = next(csv.reader([line], delimiter="\t" if file.lower().endswith(".tsv") else ","), [])
            if number == 1:
                columns = [key_type(c.strip()) for c in cells]
                continue
            cursor = 0
            for kind, cell in zip(columns, cells):
                start = line.find(cell, cursor)
                if start < 0:
                    continue
                cursor = start + len(cell)
                if kind and cell:
                    taken.append((start, cursor, kind, cell))
        else:
            for m in KEYED.finditer(line):
                kind = key_type(m["key"])
                if kind and (kind != "name" or has_patient_key):
                    taken.append((*m.span("value"), kind, m["value"]))
        for kind, shape in SHAPES.items():
            for m in shape.finditer(line):
                if not any(start < m.end() and m.start() < end for start, end, *_ in taken):
                    taken.append((*m.span(), kind, m.group()))
        for start, end, kind, value in sorted(taken):
            if not is_fake(kind, value):
                yield number, start, end, kind


def fixtures(root):
    return ((file, text) for file, text in walk(root, DATA) if Path(file).name not in NOT_FIXTURES)


def scan(root):
    return [{"skill": "synthetic-test-data", "file": file, "line": number, "type": kind}
            for file, text in fixtures(root) for number, _, _, kind in find(file, text)]


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--json"]
    report(scan(args[0] if args else "."), "--json" in sys.argv)
