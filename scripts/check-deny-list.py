"""Refuses text that holds a term from the local, gitignored .deny-list.

Usage: check-deny-list.py LABEL < text
Prints each hit by line and exits 1 if there is one. With no .deny-list it
says so and exits 0, so a fresh clone can still commit."""
import pathlib
import re
import sys


def terms(text):
    return [line.strip() for line in text.split("\n") if line.strip() and not line.strip().startswith("#")]


def hits(text, patterns):
    found = []
    for number, line in enumerate(text.split("\n"), start=1):
        for pattern in patterns:
            if re.search(pattern, line, re.IGNORECASE):
                found.append((number, pattern))
    return found


def main(label):
    deny_list = pathlib.Path(__file__).resolve().parent.parent / ".deny-list"
    if not deny_list.exists():
        print("No .deny-list: client wording was not checked. See CONTRIBUTING.md.", file=sys.stderr)
        return 0
    found = hits(sys.stdin.read(), terms(deny_list.read_text()))
    for number, pattern in found:
        print(f"{label}, line {number}: matches deny-list term /{pattern}/", file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "input"))
