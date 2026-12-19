#!/usr/bin/env python3
"""List the outside services that code talks to: known SDKs, web addresses, and addresses set by a variable.

    scan.py PATH [--json]

Reads code only. No network calls. It can't tell what is sent, or whether a BAA is signed.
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

CANNOT_SEE = "what is sent, vendors and SDKs it doesn't know, settings files, or whether a BAA is signed"


CODE = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".py", ".php", ".rb", ".java", ".kt", ".go", ".cs", ".swift", ".dart", ".vue", ".svelte"}

# Package name (or its start) and the company behind it. Add your own.
SDKS = {
    "@sentry/": "Sentry", "sentry_sdk": "Sentry", "openai": "OpenAI", "@anthropic-ai/": "Anthropic", "anthropic": "Anthropic",
    "@google/genai": "Google", "@google-cloud/": "Google Cloud", "google.cloud": "Google Cloud", "@aws-sdk/": "AWS", "boto3": "AWS",
    "@azure/": "Microsoft Azure", "twilio": "Twilio", "@sendgrid/": "SendGrid", "sendgrid": "SendGrid", "mailgun": "Mailgun",
    "postmark": "Postmark", "resend": "Resend", "@slack/": "Slack", "slack_sdk": "Slack", "stripe": "Stripe",
    "mixpanel": "Mixpanel", "posthog": "PostHog", "@amplitude/": "Amplitude", "@segment/": "Segment", "analytics-node": "Segment",
    "dd-trace": "Datadog", "ddtrace": "Datadog", "newrelic": "New Relic", "@bugsnag/": "Bugsnag", "rollbar": "Rollbar",
    "logrocket": "LogRocket", "firebase": "Google Firebase", "@supabase/": "Supabase", "@hubspot/": "HubSpot", "intercom": "Intercom",
    "@deepgram/": "Deepgram", "deepgram": "Deepgram", "elevenlabs": "ElevenLabs", "assemblyai": "AssemblyAI", "pinecone": "Pinecone",
}
IMPORT = re.compile(r"""(?:\brequire\(\s*|\bfrom(?:\s+|(?=["']))|^\s*import\s+(?:\w+\s+from\s+)?|\bimport\(\s*)["']?([@\w][\w@/.\-]*)""", re.M)
ADDRESS = re.compile(r"https?://", re.I)
HOST = re.compile(r"[A-Za-z0-9.\-]+")
BY_VARIABLE = re.compile(r"\b(?:fetch|axios(?:\.\w+)?|requests\.\w+|httpx\.\w+|got(?:\.\w+)?)\(\s*(?:process\.env|os\.environ|config|settings)\b")
OWN = re.compile(
    r"^(?:localhost|127\.|10\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.|0\.0\.0\.0)|^[^.]+$|"
    r"\.(?:internal|local|localhost|test|example|invalid)$|(?:^|\.)example\.(?:com|net|org)$|^www\.w3\.org$|^schema\.org$")


def vendor_for(package):
    for start, vendor in SDKS.items():
        if package == start or (start.endswith("/") and package.startswith(start)) or package.startswith((start + "/", start + ".")):
            return vendor
    return None


def addresses(line):
    """Yield what each web address on the line points to. Never any part of a login, as in https://user:password@host."""
    end = 0  # where the last piece of text without spaces or quotes stopped
    for start in ADDRESS.finditer(line):
        begin = start.end()
        if begin > end:
            quote = line[start.start() - 1:start.start()]
            quote = quote if quote in ("'", '"', "`") else ""
            end = re.compile(rf"[^\s{quote}]*" if quote else r"[^\s'\"`]*").match(line, begin).end()
            has_login = "@" in line[begin:end]
            if has_login:
                # The host is certain only if the login has no / ? or # in it and the text ends right here,
                # instead of being joined to more text.
                login, _, after = line[begin:end].rpartition("@")
                host = re.fullmatch(rf"({HOST.pattern})(?::\d+)?(?:[/?#].*)?", after)
                ends = quote and re.compile(rf"{quote}\s*(?:[,;)\]}}:]|$)").match(line, end)
                if not (host and ends) or re.search(r"[/?#]", login):
                    yield "address with a login in it"
                elif not OWN.search(host[1].lower()):
                    yield f"address with a login in it: {host[1].lower()}"
        if has_login:
            continue
        if host := HOST.match(line, begin):
            if re.compile(r":(?!\d|[${%])").match(line, host.end()):
                yield "address with a login in it"
            elif not OWN.search(host.group().lower()):
                yield f"address: {host.group().lower()}"
        elif line[begin:begin + 1] in ("$", "{", "%"):
            yield "address set by a variable"


def scan(root):
    findings = []
    for file, text in walk(root, CODE):
        first = {}
        for number, line in enumerate(text.splitlines(), 1):
            line = re.sub(r"^\s*/\*.*?\*/", "", line)  # a minified file can have code after its first comment
            if re.match(r"\s*(?://|#|\*|/\*)", line):
                continue
            for match in IMPORT.finditer(line):
                if vendor := vendor_for(match.group(1)):
                    first.setdefault(f"SDK: {vendor}", number)
            for kind in addresses(line):
                first.setdefault(kind, number)
            if BY_VARIABLE.search(line):
                first.setdefault("address set by a variable", number)
        findings += [{"skill": "baa-vendor-check", "file": file, "line": n, "type": kind} for kind, n in first.items()]
    return findings


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--json"]
    if len(args) > 1:
        sys.exit("Give one file or folder at a time. Nothing was scanned.")
    report(scan(args[0] if args else "."), "--json" in sys.argv, CANNOT_SEE)
