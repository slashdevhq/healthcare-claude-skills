#!/usr/bin/env python3
"""Find test data that looks like a real patient.

    scan.py PATH [--json]

Reads data files (JSON, FHIR JSON, CSV, YAML, SQL, text, HL7, XML). Prints file, line and type, never
the value. No network calls. "Looks real" means: not clearly fake by the rules in is_fake().

In JSON, CSV and YAML it uses the field names. Everywhere else it mostly sees the shape of a phone number,
email or Social Security number, so names there are missed. See CANNOT_SEE.
"""
import json
import os
import re
import sys
from bisect import bisect_right
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

# --- shared by every scan.py, so each skill folder works on its own ---
SKIP_DIRS = {".git", ".claude", "node_modules", "vendor", "dist", "build", ".next", ".venv", "venv", "__pycache__", "coverage"}
MAX_BYTES = 5_000_000


def clean(name):
    """A file name that is safe to print: no control, direction or undecodable characters."""
    name = re.sub("[\x00-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069]", "?", str(name))
    return name.encode("utf-8", "replace").decode("utf-8")


def note(message, name):
    print(f"{message}: {clean(name)}", file=sys.stderr)


def walk(root, extensions):
    """Yield (relative path, text) for each matching file. Says so when it skips one."""
    root = Path(root)
    if not root.exists():
        sys.exit(f"No such path: {clean(root)}")
    if root.is_file():
        paths = [root]
        if root.suffix.lower() not in extensions:
            note("skipped, this script doesn't read that type of file", root)
    else:
        paths = []
        unreadable = lambda error: note("skipped, can't read", os.path.relpath(error.filename, root))
        for folder, names, files in os.walk(root, onerror=unreadable):
            for name in sorted(SKIP_DIRS & set(names) - {".git", ".claude", "node_modules"}):
                note("skipped folder", os.path.relpath(Path(folder, name), root))
            names[:] = [n for n in names if n not in SKIP_DIRS]
            paths += [Path(folder, f) for f in files]
    for path in sorted(paths):
        relative = path.relative_to(root) if path != root else Path(path.name)
        if path.is_symlink():
            note("skipped, it's a link to another place", relative)
            continue
        if path.suffix.lower() not in extensions or path.name.startswith(".env") or not path.is_file():
            continue
        try:
            if path.stat().st_size > MAX_BYTES:
                note("skipped, too large", relative)
                continue
            raw = path.read_bytes()
        except OSError:
            note("skipped, can't read", relative)
            continue
        text = raw.decode("utf-8", errors="replace")
        if "\ufffd" in text or "\0" in text:
            note("not plain UTF-8 text, so results may be incomplete", relative)
        yield relative.as_posix(), text


def line_counter(text):
    """A function that turns a position in the text into a line number, quickly."""
    ends = [m.end() for m in re.finditer(r"\r\n|\n|\r", text)]
    return lambda position: bisect_right(ends, position) + 1


def report(findings, as_json, cannot_see):
    """Print file, line and type, never the value itself. Always say what the script can't see, so 0 isn't an all-clear."""
    limits = f"This script can't see {cannot_see}."
    findings = sorted(findings, key=lambda f: (f["file"], f["line"], f["type"]))
    if as_json:
        print(json.dumps(findings, indent=2))
        print(limits, file=sys.stderr)
        return
    for f in findings:
        print(f"{clean(f['file'])}:{f['line']}  {f['type']}")
    print(f"{len(findings)} found. {limits}")
# --- end shared ---

CANNOT_SEE = ('names in SQL rows, HL7, XML or sentences, a lone "name" field with no other patient field in the file, '
              'record numbers in FHIR identifiers, YAML values over several lines, JSON stored inside a string, or test data inside code')


DATA = {".json", ".ndjson", ".jsonl", ".csv", ".tsv", ".sql", ".yaml", ".yml", ".txt", ".hl7", ".xml"}
NOT_FIXTURES = {"package.json", "package-lock.json", "composer.json", "tsconfig.json", "requirements.txt", "robots.txt"}

MAYBE_PHONE = "10-digit number, maybe a phone"

KEYS = {
    "name": r"(?:full_?|first_?|last_?|middle_?|maiden_?|preferred_?)name|\w*contact_?name|surname|family|given|middle|maiden|preferred",
    "date of birth": r"dob|date_?of_?birth|_?birth_?date",
    "SSN": r"ssn|social_?security(?:_?number)?",
    "record number": r"mrn|medical_?record_?(?:number|no)",
    "phone": r"(?:home_?|cell_?|mobile_?)?phone(?:_?number)?|mobile",
    "email": r"e?mail(?:_?address)?",
    "address": r"(?:street_?|home_?)?address|street",
}
DOUBLE = r'"(?P<double>[^"\\\r\n]*(?:\\.[^"\\\r\n]*)*)"'
SINGLE = r"'(?P<single>[^'\\\r\n]*(?:(?:\\.|'')[^'\\\r\n]*)*)'"
KEYED = re.compile(rf"""(?<!\w)["']?(?P<key>[A-Za-z_]{{1,40}})["']?\s*:\s*(?:{DOUBLE}|{SINGLE})""")
# Either a clean start, or right after an escape such as \n inside a JSON string.
START = r"(?:(?<![\w-])(?<!\d\.)|(?<=\\[nrtbf])|(?<=\\u[0-9a-fA-F]{4}))"
SHAPES = [
    ("SSN", re.compile(r"(?:(?<![\d-])|(?<=\\u[0-9a-fA-F]{4}))\d{3}-\d{2}-\d{4}(?![\d-])")),
    ("phone", re.compile(
        START + r"(?:(?:\+?1[ .-]?)?(?:\([2-9]\d\d\) ?|[2-9]\d\d[ .-])[2-9]\d\d[ .-]\d{4}(?![\w-])"
        r"|\+1[2-9]\d\d[2-9]\d{6}(?!\w))")),
    (MAYBE_PHONE, re.compile(START + r"(?<![.+])1?[2-9]\d\d[2-9]\d{6}(?![\w-]|\.\d)")),
    ("email", re.compile(r"(?<![\w.+-])[\w.+-]{1,200}@[\w-]{1,63}(?:\.[\w-]{1,63})+")),
]


class Value(NamedTuple):
    start: int
    end: int
    kind: str
    text: str


@lru_cache(maxsize=10_000)
def key_type(key):
    if bare := re.fullmatch(r"patient[_-]?(\w+)", key, re.I):  # patient_name, patientPhone
        key = "full_name" if bare[1].lower() == "name" else bare[1]
    return next((kind for kind, pattern in KEYS.items() if re.fullmatch(pattern, key, re.I)), None)


def is_fake(kind, value):
    value = value.strip()
    digits = re.sub(r"\D", "", value)
    if not value:
        return True
    if kind == "SSN":
        return digits[:3] in {"000", "666"}
    if kind in ("phone", MAYBE_PHONE):
        return bool(re.search(r"55501\d\d$", digits))
    if kind == "email":
        return bool(re.search(r"@(?:.+\.)?example\.(?:com|net|org)$|\.(?:example|test|invalid|localhost)$", value, re.I))
    if kind == "date of birth":
        return bool(re.search(r"-01-01|^0?1/0?1/|^\d{4}0101$", value))
    # Whole words only, so the real surname "Testa" isn't taken for test data.
    return bool(re.search(r"(?<![^\W\d_])(?:demo|test|fake|sample|example|dummy)(?![^\W\d_])", value, re.I))


def fits(kind, value):
    """Could this be a value of that kind? A "phone" field can also hold "none" or true."""
    digits = sum(c.isdigit() for c in value)
    return {"phone": digits >= 7, "email": "@" in value, "address": " " in value.strip(), "name": any(c.isalpha() for c in value)}.get(kind, digits > 0)


BIRTH = "_birthDate"  # FHIR puts details such as the time of birth under this field


def json_fields(text):
    """Yield (key, key of the parent, start, end) for each value, at any depth and over any lines."""
    token = re.compile(r'"([^"\\\r\n]*(?:\\.[^"\\\r\n]*)*)"?|(-?\d[\d.eE+-]*)|([{}\[\]])')
    colon = re.compile(r"\s*:")
    stack, key, parent = [], "", ""
    for m in token.finditer(text):
        if m[3] in ("{", "["):
            stack.append((key, parent))
            if m[3] == "{":
                key, parent = "", BIRTH if BIRTH in (key, parent) else key
        elif m[3]:
            key, parent = stack.pop() if stack else ("", "")
        elif m[1] is not None and colon.match(text, m.end()):
            key = m[1]
        else:
            yield key, parent, *m.span(1 if m[1] is not None else 2)


def csv_fields(text):
    """The same, with the column heading as the key."""
    heading = text[:text.find("\n") % (len(text) + 1)]
    mark = max(",\t;", key=heading.count)
    field = re.compile(rf'"([^"]*(?:""[^"]*)*)"?|([^{mark}\r\n]*)')
    rest = re.compile(rf"[^{mark}\r\n]*")
    columns, first, column, position = [], True, 0, 0
    while position < len(text):
        m = field.match(text, position)
        span = m.span(1 if m[1] is not None else 2)
        if first:
            columns.append(text[slice(*span)].strip("\ufeff \""))
        else:
            yield columns[column] if column < len(columns) else "", "", *span
        position = rest.match(text, m.end()).end()
        if text[position:position + 1] == mark:
            column += 1
            position += 1
        else:
            first, column = False, 0
            position += 2 if text.startswith("\r\n", position) else 1


def yaml_fields(text):
    """The same, for `key: value` lines, `- item` lists and one-line [..] and {..}."""
    start_of_line = re.compile(r"[ \t]*(?:-[ \t]+)*(?:([\"']?)([\w.-]{1,60})\1[ \t]*:(?=[ \t]|$))?[ \t]*")
    scalar = rf"""(?:"([^"\\]*(?:\\.[^"\\]*)*)"|'([^']*(?:''[^']*)*)'|%s)"""
    plain = re.compile(scalar % r"((?:(?![ \t]#).)+)")
    in_brackets = re.compile(r"""[ \t]*(?:["']?([\w.-]{1,60})["']?[ \t]*:[ \t]*)?""" + scalar % r"([^,\[\]{}]+)")
    list_key = ""
    for line in re.finditer(r"[^\r\n]+", text):
        content, offset = line.group(), line.start()
        head = start_of_line.match(content)
        is_item = not head[2] and content.lstrip().startswith("- ")
        key = head[2] or (list_key if is_item else "")
        body = content[head.end():]
        if not body:
            list_key = key
            continue
        if not is_item:
            list_key = ""
        if not key and not is_item and body[0] not in "[{":
            continue
        base = offset + head.end()
        if body[0] in "[{":
            body = body[:max(body.rfind("]"), body.rfind("}")) + 1] or body  # the closing bracket can be on a later line
            matches = [(m[1] or key, m, (2, 3, 4)) for m in in_brackets.finditer(body)]
        else:
            matches = [(key, m, (1, 2, 3)) for m in [plain.match(body)] if m]
        for name, m, groups in matches:
            group = next(g for g in groups if m[g] is not None)
            value, quoted = m[group], group != groups[-1]
            if not quoted:
                value = value.strip()
                if not value or value[0] in "&*!|>%@`#" or "${" in value or "{{" in value or value.lower() in ("null", "~", "true", "false"):
                    continue
            start = base + m.start(group) + (0 if quoted else len(m[group]) - len(m[group].lstrip()))
            yield name, "", start, start + len(value)


def text_fields(text):
    for m in KEYED.finditer(text):
        yield m["key"], "", *m.span("double" if m["double"] is not None else "single")


def kind_of(key, parent, value):
    """The kind of value a field holds, from its name and, for FHIR, the name of the field around it."""
    if key in ("value", "number") and parent in ("telecom", "contact", "phone", "phones", "email", "emails"):
        return "email" if "@" in value else "phone"
    if (key, parent) == ("text", "name") or (key == "display" and parent in ("subject", "patient", "beneficiary", "individual")):
        return "name"
    if parent == BIRTH and key.startswith("value"):
        return "date of birth"
    if key in ("line", "text") and parent == "address":
        return "address"
    return key_type(key)


def find(file, text):
    """Every value that could belong to a patient, real-looking or not, in order and without overlaps."""
    extension = Path(file).suffix.lower()
    read = {".json": json_fields, ".jsonl": json_fields, ".ndjson": json_fields, ".yaml": yaml_fields,
            ".yml": yaml_fields, ".csv": csv_fields, ".tsv": csv_fields}.get(extension, text_fields)
    fields = list(read(text))
    # A bare "name" is often a product. It counts when the file also has a field such as a birth date or last name.
    has_patients = any(key == "resourceType" or key_type(key) not in (None, "address") for key, *_ in fields)
    values, other_numbers = [], set()
    for key, parent, start, end in fields:
        value = text[start:end]
        kind = kind_of(key, parent, value) or ("name" if key.lower() == "name" and has_patients else None)
        if kind and fits(kind, value):
            values.append(Value(start, end, kind, value))
        elif key and value.isdigit():
            other_numbers.add(start)
    starts = [v.start for v in values]

    shapes = []
    for order, (kind, shape) in enumerate(SHAPES):
        for m in shape.finditer(text):
            after = bisect_right(starts, m.start())
            covered = (after and values[after - 1].end > m.start()) or (after < len(starts) and starts[after] < m.end())
            if covered or (kind == MAYBE_PHONE and m.start() in other_numbers):
                continue
            shapes.append((m.start(), order, Value(*m.span(), kind, m.group())))
    end = 0
    for start, _, value in sorted(shapes):
        if start >= end:
            values.append(value)
            end = value.end
    return sorted(values)


def fixtures(root):
    return ((file, text) for file, text in walk(root, DATA) if Path(file).name not in NOT_FIXTURES)


def scan(root):
    findings = []
    for file, text in fixtures(root):
        line_of = line_counter(text)
        findings += [{"skill": "synthetic-test-data", "file": file, "line": line_of(v.start), "type": v.kind}
                     for v in find(file, text) if not is_fake(v.kind, v.text)]
    return findings


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--json"]
    if len(args) > 1:
        sys.exit("Give one file or folder at a time. Nothing was scanned.")
    report(scan(args[0] if args else "."), "--json" in sys.argv, CANNOT_SEE)
