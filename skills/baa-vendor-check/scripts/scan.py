#!/usr/bin/env python3
"""List the outside services that code talks to: known SDKs, web addresses, and addresses set by a variable.

    scan.py PATH [--json]

Reads code only. No network calls. It can't tell what is sent, or whether a BAA is signed.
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
IMPORT = re.compile(r"""(?:\brequire\(|\bfrom\s+|^\s*import\s+(?:\w+\s+from\s+)?|\bimport\()\s*["']?([@\w][\w@/.\-]*)""", re.M)
ADDRESS = re.compile(r"https?://([A-Za-z0-9.\-]+)")
BY_VARIABLE = re.compile(r"\b(?:fetch|axios(?:\.\w+)?|requests\.\w+|httpx\.\w+|got(?:\.\w+)?)\(\s*(?:process\.env|os\.environ|config|settings)\b")
OWN = re.compile(
    r"^(?:localhost|127\.|10\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.|0\.0\.0\.0)|^[^.]+$|"
    r"\.(?:internal|local|localhost|test|example|invalid)$|(?:^|\.)example\.(?:com|net|org)$|^www\.w3\.org$|^schema\.org$")


def vendor_for(package):
    for start, vendor in SDKS.items():
        if package == start or (start.endswith("/") and package.startswith(start)) or package.startswith((start + "/", start + ".")):
            return vendor
    return None


def scan(root):
    findings = []
    for file, text in walk(root, CODE):
        first = {}
        for number, line in enumerate(text.splitlines(), 1):
            if re.match(r"\s*(?://|#|\*|/\*)", line):
                continue
            for match in IMPORT.finditer(line):
                if vendor := vendor_for(match.group(1)):
                    first.setdefault(f"SDK: {vendor}", number)
            for host in ADDRESS.findall(line):
                if not OWN.search(host.lower()):
                    first.setdefault(f"address: {host.lower()}", number)
            if BY_VARIABLE.search(line):
                first.setdefault("address set by a variable", number)
        findings += [{"skill": "baa-vendor-check", "file": file, "line": n, "type": kind} for kind, n in first.items()]
    return findings


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--json"]
    report(scan(args[0] if args else "."), "--json" in sys.argv)
