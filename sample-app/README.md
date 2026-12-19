# Sample app: Demo Clinic

A small made-up clinic app with mistakes planted in it on purpose. It exists so the skills in this repo have something to find. **Don't run it, deploy it or copy code from it.**

- No real clinic, patient or account is in here.
- Some records are written to look real, because that's what the `synthetic-test-data` skill has to find. They're invented. The Social Security number has `00` in the middle, which [the Social Security Administration lists as invalid](https://secure.ssa.gov/poms.nsf/lnx/0110201035). The phone numbers use the `555` exchange, and the email addresses end in `.internal`, which isn't a public internet ending.
- Some lines look like mistakes but are fine. Those test for false alarms.

The answers are in [`../tests/expected.json`](../tests/expected.json). Don't open that file first if you want a fair test.
