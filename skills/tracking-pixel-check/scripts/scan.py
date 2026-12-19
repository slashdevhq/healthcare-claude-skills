#!/usr/bin/env python3
"""Find ad and analytics scripts on pages where patients book, sign in or fill in forms.

    scan.py PATH [--json]

Reads page files only. No network calls. It looks at one file at a time, so it lists trackers in
other files too (without --json): a shared header can put one on a sensitive page.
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

CANNOT_SEE = "trackers that arrive through a shared file, a tag manager or an embedded tool, or trackers it doesn't know"


PAGES = {".html", ".htm", ".jsx", ".tsx", ".vue", ".svelte", ".astro", ".php", ".erb", ".ejs", ".hbs", ".twig", ".liquid", ".cshtml"}

TRACKERS = {
    "Google tag": r"googletagmanager\.com|google-analytics\.com|\bgtag\s*\(",
    "Google Ads": r"googleadservices\.com|doubleclick\.net",
    "Meta pixel": r"connect\.facebook\.net|\bfbq\b|facebook\.com/tr\b",
    "Microsoft Clarity": r"clarity\.ms",
    "Microsoft Ads": r"bat\.bing\.com",
    "Hotjar": r"hotjar\.com",
    "LinkedIn": r"snap\.licdn\.com|px\.ads\.linkedin\.com",
    "TikTok": r"analytics\.tiktok\.com|\bttq\.",
    "Pinterest": r"s\.pinimg\.com|\bpintrk\s*\(",
    "X": r"static\.ads-twitter\.com|\btwq\s*\(",
    "FullStory": r"fullstory\.com",
    "Segment": r"cdn\.segment\.com",
}
SENSITIVE_PATH = re.compile(r"book|appoint|schedul|intake|log-?in|sign-?in|sign-?up|register|portal|patient|thank|confirm|refill|telehealth|symptom", re.I)
SENSITIVE_FIELD = re.compile(
    r"""type\s*=\s*["']password|<textarea\b|\bname\s*=\s*["'](?:\w*name|email|phone|dob|birth\w*|insurance\w*|reason|symptoms?)["']""", re.I)
COMMENTS = [(re.compile(r"<!--(?!#)"), "-->"), (re.compile(r"""(?<![\w"'*/])/\*"""), "*/")]


def drop_comments(text):
    """Blank out comments and keep the line count."""
    for opening, closing in COMMENTS:
        kept, position = [], 0
        while match := opening.search(text, position):
            end = text.find(closing, match.end())
            if end < 0:
                break
            kept += [text[position:match.start()], "\n" * text.count("\n", match.start(), end)]
            position = end + len(closing)
        text = "".join(kept) + text[position:]
    return text


def scan(root):
    findings, elsewhere = [], []
    for file, text in walk(root, PAGES):
        text = drop_comments(text.replace("\r\n", "\n"))
        sensitive = SENSITIVE_PATH.search(file) or SENSITIVE_FIELD.search(text)
        for tracker, pattern in TRACKERS.items():
            if match := re.search(pattern, text):
                row = {"skill": "tracking-pixel-check", "file": file, "line": text.count("\n", 0, match.start()) + 1, "type": tracker}
                (findings if sensitive else elsewhere).append(row)
    return findings, elsewhere


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--json"]
    if len(args) > 1:
        sys.exit("Give one file or folder at a time. Nothing was scanned.")
    found, other = scan(args[0] if args else ".")
    if other and "--json" not in sys.argv:
        print("Trackers in other files. Check whether a sensitive page loads them:")
        for row in other:
            print(f"{clean(row['file'])}:{row['line']}  {row['type']}")
        print("\nTrackers on sensitive pages:")
    report(found, "--json" in sys.argv, CANNOT_SEE)
