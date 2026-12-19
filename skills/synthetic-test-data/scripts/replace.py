#!/usr/bin/env python3
"""Replace the values scan.py finds with clearly fake ones.

    replace.py PATH            show which lines would change
    replace.py PATH --write    change the files

Point PATH at your fixtures folder only, not the whole project. Any data file inside PATH can change.

The same original value always gets the same fake one, so records still match across files.
Original values are never printed or saved. Some real values stay behind, such as names in SQL rows,
HL7 lines and sentences, so check the rest of the file. No network calls.

A file is left untouched if it isn't UTF-8 text, or if the result wouldn't be valid JSON.
"""
import json
import re
import sys
from pathlib import Path

from scan import GAPS, MAYBE_PHONE, clean, find, fixtures, is_fake, line_counter

JSON_LINES = (".jsonl", ".ndjson")
# 555-0100 to 555-0199 is only 100 numbers, so move to another area code after each 100.
AREA_CODES = [919] + [a for a in range(201, 990) if a % 100 != 11 and a not in (555, 919)]


def fake_phone(n, original):
    if n >= len(AREA_CODES) * 100:
        sys.exit("Nothing changed: too many different phone numbers for one run. Do one folder at a time.")
    area, last = AREA_CODES[n // 100], f"01{n % 100:02d}"
    if re.fullmatch(r"\+?1?\d{10}", original):
        return f"{original[:-10]}{area}555{last}"
    return f"({area}) 555-{last}"


def fake_birth_date(n, original):
    """Keep the way the date is written."""
    if re.match(r"\d{4}-\d\d-\d\d", original):
        return "1980-01-01" + re.sub(r"\d", "0", original[10:])
    if re.fullmatch(r"\d{8}", original):
        return "19800101"
    return "01/01/1980" if "/" in original else "1980-01-01"


FAKES = {
    "name": lambda n, _: f"Demo Patient {n}",
    "date of birth": fake_birth_date,
    "SSN": lambda n, _: f"000-{n // 10000 % 100:02d}-{n % 10000:04d}",
    "record number": lambda n, _: f"DEMO-MRN-{n:04d}",
    "phone": fake_phone,
    "email": lambda n, _: f"demo.{n}@example.com",
    "address": lambda n, _: f"{n} Example Street",
}


def same(kind, value):
    """What makes two values the same: the digits of a phone or SSN, otherwise the text."""
    if kind in ("phone", "SSN"):
        return re.sub(r"\D", "", value)[-10:]
    return value.strip().lower()


def can_replace(value, extension):
    """A number without quotes has to stay a number, and only phones and dates have a fake that is one."""
    if value.kind == MAYBE_PHONE:
        return False
    is_number = re.fullmatch(r"[-+]?\d[\d_]*(?:\.\d*)?(?:[eE][-+]?\d+)?", value.text)
    if not value.quoted and is_number and extension in (".json", ".yaml", ".yml", *JSON_LINES):
        return value.text.isdigit() and (value.kind, len(value.text)) in {("phone", 10), ("phone", 11), ("date of birth", 8)}
    return True


def still_valid(extension, text):
    parts = [text.lstrip("\ufeff")] if extension == ".json" else text.split("\n") if extension in JSON_LINES else []
    try:
        for part in parts:
            if part.strip():
                json.loads(part)
    except (ValueError, RecursionError):
        return False
    return True


def plan(root):
    """Work out every change before touching a file. Returns new contents, changed lines, lines left alone, refused files."""
    base = Path(root)
    files, used = [], set()
    contents, changed, left, refused = {}, [], [], []
    for file, _ in fixtures(root):
        path = base if base.is_file() else base / file
        try:
            text = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            refused.append((file, "it isn't UTF-8 text"))
            continue
        values = find(file, text)
        used |= {(v.kind, same(v.kind, v.text)) for v in values if is_fake(v.kind, v.text)}
        files.append((file, path, text, [v for v in values if not is_fake(v.kind, v.text)]))

    numbers, last = {}, {}
    for file, path, text, values in files:
        extension, line_of = path.suffix.lower(), line_counter(text)
        pieces, position, lines = [], 0, []
        for value in values:
            row = (file, line_of(value.start), value.kind)
            if not can_replace(value, extension):
                left.append(row)
                continue
            make, key = FAKES[value.kind], (value.kind, same(value.kind, value.text))
            if key not in numbers:
                n = last.get(value.kind, 0) + 1
                # Don't hand out a fake value that another record already has.
                while value.kind != "date of birth" and (value.kind, same(value.kind, make(n, ""))) in used:
                    n += 1
                numbers[key] = last[value.kind] = n
            pieces += [text[position:value.start], make(numbers[key], value.text)]
            position = value.end
            lines.append(row)
        new = "".join(pieces) + text[position:]
        if lines and not still_valid(extension, new):
            refused.append((file, "the result wouldn't be valid JSON"))
        elif lines:
            contents[path] = new
            changed += lines
    return contents, changed, left, refused


def main():
    args = [a for a in sys.argv[1:] if a != "--write"]
    if not args:
        sys.exit(__doc__)
    write = "--write" in sys.argv
    contents, changed, left, refused = plan(args[0])
    if write:
        for path, text in contents.items():
            try:
                path.write_bytes(text.encode("utf-8"))
            except OSError:
                name = path.name if path == Path(args[0]) else path.relative_to(args[0]).as_posix()
                refused.append((name, "it can't be written"))
                changed = [row for row in changed if row[0] != name]
    for file, number, kind in sorted(changed):
        print(f"{clean(file)}:{number}  {kind}")
    print(f"{len(changed)} values {'replaced' if write else 'would be replaced. Add --write to change the files'}")
    for file, number, kind in sorted(left):
        print(f"left alone, check by hand: {clean(file)}:{number}  {kind}")
    for file, reason in refused:
        print(f"not changed, {reason}: {clean(file)}")
    print(GAPS)
    sys.exit(1 if refused else 0)


if __name__ == "__main__":
    main()
