#!/usr/bin/env python3
"""Find lines that may put patient data in a log, error, analytics event or web address.

    scan.py PATH [--json]

Reads code only. Prints file, line and type, never a value. No network calls.
These are lines to check, not proven problems. "Cleaned by" means the value goes through a function whose
name sounds like it hides data. Open the function and confirm that it does.
"""
import json
import os
import re
import sys
from bisect import bisect_right
from pathlib import Path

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

CANNOT_SEE = "values that pass through a variable first, the project's own logging functions, or tracking tools it doesn't know"


CODE = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".py", ".php", ".rb", ".java", ".kt", ".go", ".cs", ".swift", ".dart", ".vue", ".svelte"}

SINKS = [
    ("log", re.compile(r"\b(?:console|logger|logging|log|Log)\s*(?:\.|::|->)\s*\w+\s*\(|(?<![\w.])(?:print|error_log)\s*\(")),
    ("error", re.compile(r"\bthrow\s+new\s+[\w\\]+\s*\(|\braise\s+\w+\s*\(|\bcapture(?:Exception|Message|_exception|_message)\s*\(|\bset(?:Extra|Context|_extra|_context)\s*\(")),
    ("analytics", re.compile(r"\b(?:track|identify|logEvent|gtag|fbq)\s*\(|\bdataLayer\.push\s*\(")),
    ("web address", re.compile(r"\b(?:redirect|location\.assign|location\.replace|window\.open)\s*\(")),
]
QUERY_STRING = re.compile(r"[?&][\w-]+=\$?\{([^}]{0,300})\}")

FIELDS = re.compile(
    r"(?<!\w)(?:patient_?name|first_?name|last_?name|full_?name|name|dob|date_?of_?birth|birth_?date|ssn|mrn|"
    r"phone|mobile|email|address|diagnos[ie]s|symptoms?|medications?|allerg(?:y|ies)|insurance_?id|"
    r"reason|visit_?note|notes?)(?!\w)", re.I)
WHOLE_RECORD = re.compile(
    r"\breq(?:uest)?\.(?:body|data|json|form|POST)\b|\$request->all\(\)|(?<![\w.])(?:patient|patients)(?![\w.\[]|\s*:)")
NOT_A_PERSON = re.compile(r"\b(?:file|err|error|e|ex|route|event|module|app|cls|self|job|queue)\.name\b|__name__")
CLEANED = re.compile(r"\b(?:\w+\.)?((?:redact|mask|scrub|hash)\w*)\s*\(", re.I)
COMMENT = re.compile(r"[ \t]*(?://|#|\*|/\*)")
BRACKET = re.compile(r"[()]")
DEFINITION = re.compile(r"\b(?:function|def|func)\s+$")


def call_text(text, start):
    """The call from `start` up to its closing bracket."""
    depth = 0
    for bracket in BRACKET.finditer(text, text.index("(", start), start + 4000):
        depth += 1 if bracket.group() == "(" else -1
        if depth == 0:
            return text[start:bracket.end()]
    return text[start:start + 400]


def values_only(code):
    """Drop fixed words inside quotes. Keep the variables placed inside them."""
    code = re.sub(r"`(?:\\.|[^`\\])*`", lambda m: " ".join(re.findall(r"\$\{([^}]*)\}", m.group())), code)
    code = re.sub(r"\b[fF](\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*')",
                  lambda m: " ".join(re.findall(r"\{([^}]*)\}", m.group())), code)
    return re.sub(r"\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'", " ", code)


def split_cleaned(code):
    """Take out anything passed through a redact, mask, scrub or hash function. Returns the rest, and what was taken out."""
    cleaned = []
    while match := CLEANED.search(code):
        call = call_text(code, match.start())
        cleaned.append((match.group(1)[:60], call[len(match.group()):]))
        code = code.replace(call, " ", 1)
    return code, cleaned


def patient_data(values):
    values = NOT_A_PERSON.sub(" ", values)
    return "whole record" if WHOLE_RECORD.search(values) else "patient field" if FIELDS.search(values) else None


def scan(root):
    findings = []
    for file, text in walk(root, CODE):
        line_of = line_counter(text)
        starts = [0] + [m.end() for m in re.finditer(r"\r\n|\n|\r", text)]
        comment_ends = {}

        def in_comment(position):
            """True if the line is a comment. A minified file can have code after /* ... */ on the same line."""
            start = starts[line_of(position) - 1]
            if start not in comment_ends:
                match = COMMENT.match(text, start)
                end = len(text) if match else -1
                if match and match.group().endswith("/*"):
                    end = text.find("*/", match.end()) % (len(text) + 1)
                comment_ends[start] = end
            return position < comment_ends[start]

        def add(position, kind):
            findings.append({"skill": "phi-in-logs", "file": file, "line": line_of(position), "type": kind})

        for kind, sink in SINKS:
            for match in sink.finditer(text):
                if in_comment(match.start()) or DEFINITION.search(text[max(0, match.start() - 40):match.start()]):
                    continue
                values, cleaned = split_cleaned(values_only(call_text(text, match.start())))
                if found := patient_data(values):
                    add(match.start(), f"{found} in {kind}")
                for function, inside in cleaned:
                    if patient_data(inside):
                        add(match.start(), f"cleaned by {function}, check it")
        for match in QUERY_STRING.finditer(text):
            if FIELDS.search(match.group(1)):
                add(match.start(), "patient field in web address")
    return list({(f["file"], f["line"], f["type"]): f for f in findings}.values())


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--json"]
    if len(args) > 1:
        sys.exit("Give one file or folder at a time. Nothing was scanned.")
    report(scan(args[0] if args else "."), "--json" in sys.argv, CANNOT_SEE)
