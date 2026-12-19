#!/usr/bin/env python3
"""Find ad and analytics scripts on pages where patients book, sign in or fill in forms.

    scan.py PATH [--json]

Reads page files only. No network calls. It looks at one file at a time, so it lists trackers in
other files too (without --json): a shared header can put one on a sensitive page.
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
COMMENT = re.compile(r"<!--(?!#).*?-->|/\*.*?\*/|\{/\*.*?\*/\}", re.S)


def scan(root):
    findings, elsewhere = [], []
    for file, text in walk(root, PAGES):
        text = COMMENT.sub(lambda m: "\n" * m.group().count("\n"), text)
        sensitive = SENSITIVE_PATH.search(file) or SENSITIVE_FIELD.search(text)
        for tracker, pattern in TRACKERS.items():
            if match := re.search(pattern, text):
                row = {"skill": "tracking-pixel-check", "file": file, "line": text.count("\n", 0, match.start()) + 1, "type": tracker}
                (findings if sensitive else elsewhere).append(row)
    return findings, elsewhere


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--json"]
    found, other = scan(args[0] if args else ".")
    report(found, "--json" in sys.argv)
    if other and "--json" not in sys.argv:
        print("\nTrackers in other files. Check whether a sensitive page loads them:")
        for row in other:
            print(f"{row['file']}:{row['line']}  {row['type']}")
