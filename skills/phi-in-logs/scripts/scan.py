#!/usr/bin/env python3
"""Find lines that may put patient data in a log, error, analytics event or web address.

    scan.py PATH [--json]

Reads code only. Prints file, line and type, never a value. No network calls.
These are lines to check, not proven problems.
"""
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


CODE = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".py", ".php", ".rb", ".java", ".kt", ".go", ".cs", ".swift", ".dart", ".vue", ".svelte"}

SINKS = [
    ("log", re.compile(r"\b(?:console|logger|logging|log|Log)\s*(?:\.|::|->)\s*\w+\s*\(|(?<![\w.])(?:print|error_log)\s*\(")),
    ("error", re.compile(r"\bthrow\s+new\s+[\w\\]+\s*\(|\braise\s+\w+\s*\(|\bcapture(?:Exception|Message|_exception|_message)\s*\(|\bset(?:Extra|Context|_extra|_context)\s*\(")),
    ("analytics", re.compile(r"\b(?:track|identify|logEvent|gtag|fbq)\s*\(|\bdataLayer\.push\s*\(")),
    ("web address", re.compile(r"\b(?:redirect|location\.assign|location\.replace|window\.open)\s*\(")),
]
QUERY_STRING = re.compile(r"[?&][\w-]+=\$?\{([^}]*)\}")

FIELDS = re.compile(
    r"(?<!\w)(?:patient_?name|first_?name|last_?name|full_?name|name|dob|date_?of_?birth|birth_?date|ssn|mrn|"
    r"phone|mobile|email|address|diagnos[ie]s|symptoms?|medications?|allerg(?:y|ies)|insurance_?id|"
    r"reason|visit_?note|notes?)(?!\w)", re.I)
WHOLE_RECORD = re.compile(
    r"\breq(?:uest)?\.(?:body|data|json|form|POST)\b|\$request->all\(\)|(?<![\w.])(?:patient|patients)(?![\w.\[]|\s*:)")
NOT_A_PERSON = re.compile(r"\b(?:file|err|error|e|ex|route|event|module|app|cls|self|job|queue)\.name\b|__name__")
CLEANED = re.compile(r"\b(?:\w+\.)?(?:redact|mask|scrub|hash)\w*\s*\(", re.I)


def call_text(text, start):
    """The call from `start` up to its closing bracket."""
    depth = 0
    for i in range(text.index("(", start), min(len(text), start + 4000)):
        depth += {"(": 1, ")": -1}.get(text[i], 0)
        if depth == 0:
            return text[start:i + 1]
    return text[start:start + 400]


def values_only(code):
    """Drop fixed words inside quotes. Keep the variables placed inside them."""
    code = re.sub(r"`(?:\\.|[^`\\])*`", lambda m: " ".join(re.findall(r"\$\{([^}]*)\}", m.group())), code)
    code = re.sub(r"\b[fF](\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*')",
                  lambda m: " ".join(re.findall(r"\{([^}]*)\}", m.group())), code)
    return re.sub(r"\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'", " ", code)


def drop_cleaned(code):
    """Drop anything already passed through a redact, mask, scrub or hash function."""
    while match := CLEANED.search(code):
        code = code.replace(call_text(code, match.start()), " ", 1)
    return code


def scan(root):
    findings = []
    for file, text in walk(root, CODE):
        def add(position, kind):
            findings.append({"skill": "phi-in-logs", "file": file, "line": text.count("\n", 0, position) + 1, "type": kind})

        for kind, sink in SINKS:
            for match in sink.finditer(text):
                before = text[text.rfind("\n", 0, match.start()) + 1:match.start()]
                if re.match(r"\s*(?://|#|\*|/\*)", before) or re.search(r"\b(?:function|def|func)\s+$", before):
                    continue
                values = NOT_A_PERSON.sub(" ", drop_cleaned(values_only(call_text(text, match.start()))))
                if WHOLE_RECORD.search(values):
                    add(match.start(), f"whole record in {kind}")
                elif FIELDS.search(values):
                    add(match.start(), f"patient field in {kind}")
        for match in QUERY_STRING.finditer(text):
            if FIELDS.search(match.group(1)):
                add(match.start(), "patient field in web address")
    return list({(f["file"], f["line"], f["type"]): f for f in findings}.values())


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--json"]
    report(scan(args[0] if args else "."), "--json" in sys.argv)
