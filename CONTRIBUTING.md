# Suggest a change

Missed problems and false alarms are the most useful reports.

## Before you post

**Never post patient data, real logs, client code or a live security hole.** Rebuild the problem in a few made-up lines. Use `Demo Patient`, `example.com` and `555-01xx` numbers.

## What to send

1. The skill you used
2. A short made-up example
3. What it reported, and what it should have reported

## Changing a skill or script

1. Add a made-up case to `sample-app/`, or a small test in `tests/test_skills.py`.
2. If you changed the sample app, update `scripts/make_expected.py` and run `python3 scripts/make_expected.py`. It writes the answers with the right line numbers.
3. Run `python3 tests/score.py`, and update the tables in the README to match.
4. Run `python3 -m unittest discover tests`.
5. Open a pull request. Say what got better **and** what got worse.

Scripts use only Python's standard library and make no network calls. Please keep it that way.
