#!/usr/bin/env python3
"""Replace the values scan.py finds with clearly fake ones.

    replace.py PATH            show which lines would change
    replace.py PATH --write    change the files

The same original value always gets the same fake one, so records still match across files.
Original values are never printed or saved. Names inside sentences, SQL rows and HL7 lines are
NOT found, so check the rest of every changed line. No network calls.
"""
import sys
from pathlib import Path

from scan import find, fixtures

FAKES = {
    "name": lambda n: f"Demo Patient {n}",
    "date of birth": lambda n: "1980-01-01",
    "SSN": lambda n: f"000-00-{n % 10000:04d}",
    "record number": lambda n: f"DEMO-MRN-{n:04d}",
    "phone": lambda n: f"(919) 555-01{n % 100:02d}",
    "email": lambda n: f"demo.{n}@example.com",
    "address": lambda n: f"{n} Example Street",
}


def replace(root, write):
    seen, changed = {}, []
    base = Path(root)
    for file, text in fixtures(root):
        lines = text.splitlines(keepends=True)
        # Right to left, so earlier positions on the line stay correct.
        for number, start, end, kind in sorted(find(file, text), reverse=True):
            line = lines[number - 1]
            values = seen.setdefault(kind, {})
            number_for_value = values.setdefault(line[start:end], len(values) + 1)
            lines[number - 1] = line[:start] + FAKES[kind](number_for_value) + line[end:]
            changed.append((file, number, kind))
        if write and "".join(lines) != text:
            target = base if base.is_file() else base / file
            target.write_text("".join(lines), encoding="utf-8")
    return sorted(changed)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--write"]
    if not args:
        sys.exit(__doc__)
    write = "--write" in sys.argv
    changes = replace(args[0], write)
    for file, number, kind in changes:
        print(f"{file}:{number}  {kind}")
    print(f"{len(changes)} values {'replaced' if write else 'would be replaced. Add --write to change the files'}")
