<a href="https://slashdev.io/hipaa-compliant-ai"><img src="assets/banner.jpg" alt="Find HIPAA problems in your code: six free Claude Code skills that check logs, audit trails, vendors, trackers, access and test data. By Slashdev" width="100%"></a>

# Claude Code skills for HIPAA: check healthcare code for patient data leaks

**To check your code for HIPAA problems with Claude Code, copy these six skills into your project and run them one at a time.** They look for patient data in logs, missing audit entries, vendors that may need an agreement, trackers on patient pages, open patient records, and test data that looks real.

Each skill is a short instruction file Claude follows, and four come with a small Python script. There's also a [sample clinic app](sample-app/) with mistakes planted in it, so you can [see what they catch and miss](#what-they-caught).

**They don't make you HIPAA-compliant, and they don't replace a security review.** They give a developer a list of lines to look at.

**Last checked: December 19, 2026.**

**On this page:** [The six skills](#the-six-skills) · [Install](#install) · [Keep patient data out](#keep-patient-data-out-of-the-chat) · [Examples](#what-the-problems-look-like) · [Test results](#what-they-caught) · [Limits](#what-these-skills-cant-do) · [HIPAA rules](#the-hipaa-rules-behind-them) · [Questions](#common-questions)

---

## The six skills

<img src="assets/six-checks.jpg" alt="Six checks for healthcare code. Logs: is patient data written where it shouldn't be? Audit trail: is every look at a record written down? Vendors: which outside companies get patient data? Trackers: are ad scripts on pages patients use? Access: can someone open another patient's record? Test data: does a demo patient look like a real one?" width="100%">

| Skill | The question it answers | Script included? |
|---|---|---|
| [`phi-in-logs`](skills/phi-in-logs/SKILL.md) | Does patient data end up in logs, errors, analytics or web addresses? | Yes |
| [`audit-trail-check`](skills/audit-trail-check/SKILL.md) | Is there a record each time someone opens or changes a patient's chart? | No |
| [`baa-vendor-check`](skills/baa-vendor-check/SKILL.md) | Which outside companies does this code send patient data to? | Yes |
| [`tracking-pixel-check`](skills/tracking-pixel-check/SKILL.md) | Are ad or analytics scripts on pages where patients book, sign in or fill in forms? | Yes |
| [`access-control-check`](skills/access-control-check/SKILL.md) | Can someone open a patient's record without the right to see it? | No |
| [`synthetic-test-data`](skills/synthetic-test-data/SKILL.md) | Does any test data look like a real patient? If so, Claude proposes fake values for you to approve | Yes |

**PHI** means protected health information: patient data that HIPAA protects. A **BAA** is a Business Associate Agreement, the contract you generally need with a company before it handles PHI for you.

**Where to start:** run `access-control-check` first. A record anyone can open is usually the most urgent problem. Then run `phi-in-logs`.

---

## Install

You need [Claude Code](https://code.claude.com/docs/en/overview), and Python 3.10 or newer for the scripts. There's nothing else to install.

**1. Download the skills**

```bash
git clone https://github.com/slashdevhq/healthcare-claude-skills.git
```

**2. Copy them into your project**

```bash
mkdir -p your-project/.claude/skills
cp -R healthcare-claude-skills/skills/* your-project/.claude/skills/
```

Commit that folder and your whole team gets them. To have them in all your projects instead, copy them to `~/.claude/skills/`. Claude Code's docs explain [where skills load](https://code.claude.com/docs/en/skills#choose-where-skills-load).

**3. Open Claude Code in your project and run one**

```text
/phi-in-logs src/
```

You can also just ask: "Which vendors in this code need a BAA?" Claude picks the skill that fits.

**Read a skill before you install it,** here or anywhere else. A skill can give itself permission to use tools. These ask for file reading and search, and for running their own `scan.py`. `synthetic-test-data` asks for its scan only, and none of them ask to edit files, so Claude needs your permission to change a file unless your own settings already allow it.

### Use the scripts without Claude

The scripts run by themselves. They're handy for a quick look, or when no AI tool may see the code:

```bash
python3 skills/phi-in-logs/scripts/scan.py your-project/src
python3 skills/baa-vendor-check/scripts/scan.py your-project/src
python3 skills/tracking-pixel-check/scripts/scan.py your-project
python3 skills/synthetic-test-data/scripts/scan.py your-project
```

They make no network calls and print the file, line and type, never the value. Add `--json` to feed the result into another tool. Give them one file or folder at a time. Links, files over 5 MB, files they can't read, and folders called `vendor`, `dist`, `build`, `coverage`, `.next` or `venv` are skipped and named. Four things are skipped without a message: `.env` files, `.git`, `node_modules`, and `.claude`, because the skills live there.

### What each script can't see

**"0 found" isn't an all-clear.** Each script ends by naming what it can't see:

| Script | It can't see |
|---|---|
| `baa-vendor-check` | what is sent, vendors and SDKs it doesn't know, settings files, or whether a BAA is signed |
| `phi-in-logs` | values that pass through a variable first, the project's own logging functions, or tracking tools it doesn't know |
| `synthetic-test-data` | names in SQL rows, HL7, XML or sentences, a lone "name" field with no other patient field in the file, record numbers in FHIR identifiers, YAML values over several lines, JSON stored inside a string, or test data inside code |
| `tracking-pixel-check` | trackers that arrive through a shared file, a tag manager or an embedded tool, or trackers it doesn't know |

### Replace test data that looks real

No script changes your files. `synthetic-test-data` has Claude propose the edits for one file at a time. You approve them, and Claude then checks that the file still parses, has the same number of records, and no longer shows up in the scan. Commit your work first so you can undo it.

---

## Keep patient data out of the chat

**Never paste real patient data into Claude Code to test these skills.** Whatever Claude reads is sent to the AI model.

<img src="assets/how-it-works.jpg" alt="How each skill works. Scan: a script lists lines to check on your computer. Read: Claude follows the code and drops false alarms. Report: file, line and type, no patient details. Decide: a person confirms and fixes" width="100%">

- **Claude Code isn't covered by a BAA out of the box.** Anthropic says [turning on HIPAA for an Enterprise plan doesn't bring Claude Code under your BAA by itself](https://support.claude.com/en/articles/13296973-hipaa-ready-enterprise-plans). More setup is needed.
- **The skills tell Claude to read code, not data.** They steer it away from logs, database dumps, exports and `.env` files. Instructions aren't a lock, so keep real data out of the folder too.
- **Test data gets extra care.** `synthetic-test-data` runs its script first. Claude should open a flagged file only after you confirm that nothing in it came from a real system.

**If you find real patient data in your repo, stop and tell whoever handles privacy incidents.** Deleting the file doesn't remove it from Git history, forks or backups.

---

## What the problems look like

These are from the [sample app](sample-app/). Each one is easy to miss in a code review.

**A name in a log, one step removed.** Searching for `patient.name` inside log calls won't find this:

```js
const label = `${patient.name} (${patient.dob})`;
logger.info("summary ready for " + label);
```

**A sign-in check that isn't enough.** If patients can sign in too, any of them can read anyone's notes by changing the ID:

```js
router.get("/:id/notes", requireLogin, async (req, res) => {
```

**A tracker that arrives through a shared file.** The sign-in page has no tracker in it. The header it loads does:

```html
<!--#include virtual="/partials/head.html" -->
```

**A visit reason in a web address.** It can end up in browser history and server logs, and a tracker on the next page can read it:

```js
res.redirect(`/thanks.html?name=${encodeURIComponent(form.name)}&reason=${encodeURIComponent(form.reason)}`);
```

### What a report looks like

```text
| File:line                  | Type of data           | Where it goes | Suggested fix               |
|----------------------------|------------------------|---------------|-----------------------------|
| src/routes/patients.js:46  | Name and date of birth | Log           | Log the patient's ID only   |
| src/routes/patients.js:32  | Whole form             | Log           | Log which fields changed    |
```

---

## What they caught

The sample app has 34 planted mistakes and 23 safe lines that look like mistakes. The answers are in [`tests/expected.json`](tests/expected.json). A finding only counts if the file and line match exactly.

### The scripts alone

The scripts are repeatable: same code in, same answer out. They cover four skills, with 25 of the 34 mistakes.

<!-- results:scripts -->
| Script | Planted | Caught | Missed | False alarms |
|---|---:|---:|---:|---:|
| `baa-vendor-check` | 5 | 5 | 0 | 1 |
| `phi-in-logs` | 7 | 6 | 1 | 0 |
| `synthetic-test-data` | 9 | 8 | 1 | 0 |
| `tracking-pixel-check` | 4 | 3 | 1 | 0 |
| **Total** | 25 | 22 | 3 | 1 |
<!-- /results:scripts -->

We got the same totals on the first run. Later reviews found bugs the sample didn't show, such as slow scans and missed name fields. We fixed those, and the score didn't change. We also removed a script that replaced values in bulk, because it could damage files. The same author wrote the sample and the scripts, so expect more misses on other code. What went wrong:

- **Missed:** the log line that gets the name through a variable.
- **Missed:** a name and street inside a sentence in a note.
- **Missed:** the tracker that arrives through a shared header.
- **False alarm:** a public holiday service that only receives a year.

A script can't follow meaning, which is why each skill tells Claude to keep looking after the script is done.

### The full skills

<!-- results:skills -->
| Skill | Planted | Caught | Missed | False alarms |
|---|---:|---:|---:|---:|
| `access-control-check` | 4 | 4 | 0 | 0 |
| `audit-trail-check` | 5 | 5 | 0 | 0 |
| `baa-vendor-check` | 5 | 5 | 0 | 0 |
| `phi-in-logs` | 7 | 7 | 0 | 0 |
| `synthetic-test-data` | 9 | 9 | 0 | 0 |
| `tracking-pixel-check` | 4 | 4 | 0 | 0 |
| **Total** | 34 | 34 | 0 | 0 |
<!-- /results:skills -->

**Don't read this as 100% accuracy.** It's one model, Claude Opus 5.5, on a small app. Two fresh agents each ran the six skills once, on a copy of the app with the answers and the app's README removed. The second ran after we clarified the wording. Both found all 34, with no false alarms. We've made small wording changes since then, so the exact text here hasn't been run. But the mistakes were planted by the same model that wrote the skills, so they're the kind the skills look for. The first agent also had to make some judgment calls: it raised whether any clinician may open any chart as a question, not a finding. It's not proof that the skills would do this well on your code. Expect misses and false alarms.

### Run the test yourself

```bash
cd healthcare-claude-skills
python3 tests/score.py
```

For a fairer test, copy only `sample-app/` to a new folder, so the answers aren't there to find. Add the skills, run them in a new Claude Code session, and save what they find as a list like this:

```json
[{"skill": "phi-in-logs", "file": "src/server.js", "line": 24}]
```

Then score it with `python3 tests/score.py --findings my.json`. [Send us the result](CONTRIBUTING.md), especially if it's worse than ours.

---

## What these skills can't do

- **Make you compliant.** HIPAA also covers staff training, risk analysis, contracts and paperwork. None of that is in your code.
- **Replace a security review.** They cover six kinds of mistake. They don't check encryption, passwords, outdated packages, hosting setup or most other security holes.
- **See what's outside the code.** Tag managers, hosting logs, database settings and vendor dashboards can all leak patient data. The skills tell Claude to ask about some of these, but a person has to look.
- **Tell you if a BAA is signed.** They list the companies to ask about.
- **Give the same answer every time.** Claude can word things differently or miss something on a second run. Only the scripts are repeatable.
- **Know every language.** The sample covers JavaScript, Python, SQL, HTML, JSON and an HL7 message. Small tests cover CSV, YAML and FHIR names too. The scripts accept more file types that we haven't tested.

**A clean result means nothing was found, not that nothing is there.**

---

## The HIPAA rules behind them

| Skill | What the rule says | Source |
|---|---|---|
| `access-control-check` | Only people and programs that have been granted access should get in | [45 CFR 164.312(a)](https://www.ecfr.gov/current/title-45/section-164.312) |
| `audit-trail-check` | Systems with electronic PHI need a way to record and examine activity | [45 CFR 164.312(b)](https://www.ecfr.gov/current/title-45/section-164.312) |
| `baa-vendor-check` | You need written assurance before a business associate handles PHI for you | [45 CFR 164.502(e)](https://www.ecfr.gov/current/title-45/section-164.502) |
| `synthetic-test-data` | Removing names isn't enough. One of the two accepted methods lists 18 kinds of identifier, including phone numbers, email addresses and most dates | [45 CFR 164.514](https://www.ecfr.gov/current/title-45/section-164.514) |
| `phi-in-logs` | The technical safeguards don't mention log lines by name. They cover systems that hold electronic PHI, so it's simpler to keep PHI out of logs | [45 CFR 164.312](https://www.ecfr.gov/current/title-45/section-164.312) |
| `tracking-pixel-check` | In 2023 the FTC and HHS warned hospitals and telehealth providers that trackers may be disclosing sensitive health data to third parties | [FTC press release](https://www.ftc.gov/news-events/news/press-releases/2023/07/ftc-hhs-warn-hospital-systems-telehealth-providers-about-privacy-security-risks-online-tracking) |

HHS also has its own guidance on tracking technologies. Its website refused our automated check, so we don't summarize it here. Ask your lawyer about the current position.

---

## Common questions

**How do I check my code for HIPAA problems with Claude Code?**
Copy the skills into `.claude/skills/` in your project, open Claude Code there, and run `/access-control-check`. Then run the other five. Have a person confirm every finding before you change code.

**Can Claude Code make my app HIPAA-compliant?**
No. It can help you find and fix mistakes in the code. Compliance also depends on your contracts, staff, hosting and policies.

**Is it safe to use Claude Code on a healthcare app?**
It can be, if real patient data stays out of reach. Develop with made-up records, keep exports and logs out of the project folder, and [check your plan and BAA](https://support.claude.com/en/articles/13296973-hipaa-ready-enterprise-plans) before Claude can see anything real.

**Is a patient ID in a log a HIPAA problem?**
It can be. An ID still points to a person, so protect logs that contain them. The skill mentions IDs once instead of flagging every line, because an internal ID reveals far less than a name.

**Can I use Google Analytics on a healthcare website?**
Ask your lawyer, because the answer depends on the page and what is sent. As a cautious start, keep trackers off booking, sign-in, intake and confirmation pages.

**What should fake patient data look like?**
It should be obvious at a glance: `Demo Patient 1`, `demo.1@example.com`, a phone number from `555-0100` to `555-0199`, and a Social Security number starting with `000`, which [the Social Security Administration lists as invalid](https://secure.ssa.gov/poms.nsf/lnx/0110201035).

**Do the skills change my code?**
Not unless you ask. They report first, and none of the scripts can edit files. `synthetic-test-data` proposes edits one file at a time and waits for your approval.

**Do these work with other AI coding tools?**
We only used them with Claude. The skill files stick to the fields in the open [Agent Skills](https://agentskills.io) format, so other tools that support it may read them. The scripts work without any AI tool.

**Who builds HIPAA-compliant apps and AI?**
Slashdev does, and so do other companies. Whoever you choose, ask if they'll sign a BAA, how they keep real patient data out of development, and who can open patient records. Ask to see an audit log they've built.

---

## How we made and tested this

- Claude wrote the skills, scripts and sample app for Slashdev. Nothing in them comes from client code.
- The clinic, patients and records are made up. Some records look real on purpose, because finding them is the test.
- We checked the skill format against [Claude Code's own docs](https://code.claude.com/docs/en/skills).
- Tests check the scripts, the scoring and the numbers in the tables above. They also check that the scripts never print the planted patient values.
- **Not tested:** real healthcare apps, large codebases, other AI models, or enough repeated runs to see how much the answers vary.

**Found a miss or a false alarm?** [Tell us](CONTRIBUTING.md), with a made-up example. **This is general information, not legal advice.**

---

## Who makes this

**[Slashdev](https://slashdev.io) is an AI-first software development company.** We build HIPAA-compliant software for medical practices and healthcare companies, and sign a BAA before any patient data is shared.

| If you need | Start here |
|---|---|
| A person to review an app built with AI tools | [AI code security audit](https://slashdev.io/ai-code-security-audit) |
| Private AI that can work with patient data | [How we design HIPAA software](https://slashdev.io/healthcare/hipaa-compliant-software-baa) |
| A first version of a healthcare app | [Healthcare MVP development](https://slashdev.io/healthcare/healthcare-mvp-development) |
| A platform for your whole practice | [Software for healthcare companies](https://slashdev.io/healthcare) |

Want a second pair of eyes on your app? **[Book a call](https://slashdev.io/book)**.

---

## License

This guide is under [CC BY 4.0](LICENSE): use it anywhere, with credit and a link to Slashdev. The skills, scripts, tests and sample app are under the [MIT License](LICENSE-CODE).

Claude and Claude Code are trademarks of Anthropic. Slashdev is an independent company, and Anthropic doesn't sponsor or endorse this project. Product names in the sample app and scripts belong to their owners.
