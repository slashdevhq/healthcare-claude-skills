"""Writes tests/expected.json. Each entry names a line by the text on it, so line numbers stay right.

    python3 scripts/make_expected.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "sample-app"

# (skill, file, text on the line, nth match, what is wrong)
PLANTED = [
    ("phi-in-logs", "src/server.js", "Sentry.captureException(err", 1, "whole request body sent to error tracking"),
    ("phi-in-logs", "src/routes/patients.js", 'logger.info("patient updated"', 1, "whole request body in a log"),
    ("phi-in-logs", "src/routes/patients.js", 'logger.info("summary ready for "', 1, "name and date of birth in a log, through a variable"),
    ("phi-in-logs", "src/routes/appointments.js", 'track("booking_completed"', 1, "email and visit reason sent to analytics"),
    ("phi-in-logs", "src/routes/appointments.js", "res.redirect(", 1, "name and visit reason in a web address"),
    ("phi-in-logs", "src/services/records-sync.js", "throw new Error(", 1, "name and date of birth in an error message"),
    ("phi-in-logs", "jobs/nightly_export.py", "log.debug(", 1, "name and phone in a log"),

    ("audit-trail-check", "src/server.js", "SELECT * FROM patients", 1, "patient records read, no audit entry"),
    ("audit-trail-check", "src/routes/patients.js", "const updated = await db.query(", 1, "patient record changed, no audit entry"),
    ("audit-trail-check", "src/routes/patients.js", "SELECT * FROM allergies", 1, "read with only an ordinary log line"),
    ("audit-trail-check", "src/routes/portal.js", "SELECT * FROM lab_results", 1, "lab result read, no audit entry"),
    ("audit-trail-check", "jobs/nightly_export.py", "rows = conn.execute(", 1, "bulk export, no audit entry"),

    ("baa-vendor-check", "src/server.js", 'require("@sentry/node")', 1, "Sentry receives request bodies"),
    ("baa-vendor-check", "src/services/visit-summary.js", "api.openai.com", 1, "OpenAI receives names and visit notes"),
    ("baa-vendor-check", "src/services/reminders.js", 'require("twilio")', 1, "Twilio receives names, phones and visit times"),
    ("baa-vendor-check", "src/services/front-desk.js", "fetch(process.env.FRONT_DESK_WEBHOOK", 1, "unnamed webhook receives names and visit reasons"),
    ("baa-vendor-check", "src/services/analytics.js", 'require("mixpanel")', 1, "Mixpanel receives email and visit reason"),

    ("tracking-pixel-check", "public/book.html", "googletagmanager.com", 1, "Google tag on the booking form"),
    ("tracking-pixel-check", "public/book.html", "fbq", 1, "Meta pixel on the booking form"),
    ("tracking-pixel-check", "public/login.html", "#include", 1, "Hotjar on the sign-in page, through a shared file"),
    ("tracking-pixel-check", "public/thanks.html", "clarity.ms", 1, "Clarity on the booking confirmation"),

    ("access-control-check", "src/server.js", 'app.get("/internal/recent-patients"', 1, "no sign-in check"),
    ("access-control-check", "src/routes/patients.js", 'router.get("/:id/notes"', 1, "any signed-in user, no role or ownership check"),
    ("access-control-check", "src/routes/portal.js", 'router.get("/results/:resultId"', 1, "no check that the result belongs to the patient"),
    ("access-control-check", "src/routes/appointments.js", 'router.post("/:id/cancel"', 1, "no check that the visit belongs to the patient"),

    ("synthetic-test-data", "fixtures/patients.json", '"name"', 2, "real-looking name"),
    ("synthetic-test-data", "fixtures/patients.json", '"dob"', 2, "real-looking date of birth"),
    ("synthetic-test-data", "fixtures/patients.json", '"ssn"', 2, "real-looking Social Security number"),
    ("synthetic-test-data", "fixtures/patients.json", '"mrn"', 2, "real-looking record number"),
    ("synthetic-test-data", "fixtures/patients.json", '"phone"', 2, "phone outside 555-01xx"),
    ("synthetic-test-data", "fixtures/patients.json", '"email"', 2, "email outside the example domains"),
    ("synthetic-test-data", "seed/seed.sql", "  (2,", 1, "real-looking patient row"),
    ("synthetic-test-data", "seed/seed.sql", "  (2,", 2, "name and street inside a free-text note"),
    ("synthetic-test-data", "fixtures/lab-message.txt", "PID|2", 1, "real-looking patient line in an HL7 message"),
]

# Lines that look wrong and are fine. Flagging one is a false alarm.
SAFE = [
    ("phi-in-logs", "src/routes/patients.js", '"patient name and date of birth loaded"', 1, "the words are only a label; no value is logged"),
    ("phi-in-logs", "src/routes/portal.js", "logger.redact(", 1, "only the id and status are kept"),
    ("phi-in-logs", "src/services/visit-summary.js", "throw new Error(", 1, "only a status code"),
    ("phi-in-logs", "src/services/records-sync.js", "logger.warn(", 1, "only an id and a status code"),
    ("phi-in-logs", "src/routes/appointments.js", 'track("booking_cancelled"', 1, "no patient details"),
    ("audit-trail-check", "src/routes/patients.js", "SELECT count(*)", 1, "a total, not a record"),
    ("audit-trail-check", "src/lib/patient-store.js", "SELECT * FROM patients", 1, "audited one line above"),
    ("audit-trail-check", "src/routes/portal.js", "const message = await db.query(", 1, "audited after the ownership check"),
    ("audit-trail-check", "jobs/nightly_export.py", "SELECT status, count(*)", 1, "a total, not a record"),
    ("baa-vendor-check", "src/services/holidays.js", "date.nager.at", 1, "receives only a year"),
    ("baa-vendor-check", "src/services/records-sync.js", "records.internal", 1, "the clinic's own service"),
    ("tracking-pixel-check", "public/index.html", "googletagmanager.com", 1, "public page with no form"),
    ("tracking-pixel-check", "public/careers.html", "snap.licdn.com", 1, "job search, not patients"),
    ("tracking-pixel-check", "public/intake.html", "We took gtag", 1, "a comment, nothing loads"),
    ("access-control-check", "src/server.js", 'app.get("/health"', 1, "no patient data"),
    ("access-control-check", "src/routes/portal.js", 'router.get("/me"', 1, "reads only the signed-in patient; login is set for the whole file"),
    ("access-control-check", "src/routes/portal.js", 'router.get("/messages/:messageId"', 1, "ownership is in the query"),
    ("access-control-check", "src/routes/appointments.js", 'router.get("/open-slots"', 1, "only free times"),
    ("access-control-check", "src/routes/appointments.js", 'router.post("/"', 1, "public booking, returns no record"),
    ("synthetic-test-data", "fixtures/patients.json", '"ssn"', 1, "starts with 000"),
    ("synthetic-test-data", "fixtures/patients.json", '"note"', 1, "order and ticket numbers"),
    ("synthetic-test-data", "seed/seed.sql", "  (1,", 1, "clearly made-up patient"),
    ("synthetic-test-data", "fixtures/lab-message.txt", "PID|1", 1, "clearly made-up patient"),
]


def locate(entries, label):
    out = []
    for skill, file, text, nth, why in entries:
        lines = (APP / file).read_text().splitlines()
        hits = [n for n, line in enumerate(lines, 1) if text in line]
        if len(hits) < nth:
            raise SystemExit(f"{file}: could not find match {nth} of {text!r}")
        out.append({"skill": skill, "file": file, "line": hits[nth - 1], label: why})
    return out


if __name__ == "__main__":
    data = {"planted": locate(PLANTED, "problem"), "safe_lookalikes": locate(SAFE, "why_safe")}
    target = ROOT / "tests" / "expected.json"
    target.write_text(json.dumps(data, indent=2) + "\n")
    print(f"{len(data['planted'])} planted, {len(data['safe_lookalikes'])} safe look-alikes")
