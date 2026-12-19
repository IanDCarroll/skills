"""Checks that each pin in pins.txt matches its marketplace.json entry's ref and sha.

check-pins.py [ROOT]"""
import json
import pathlib
import sys


def pins(text):
    """Each line is a repo, its release tag and the commit the tag points to."""
    return [line.split() for line in text.splitlines()]


def problems(pin_text, marketplace):
    sources = {entry["source"]["url"]: entry for entry in marketplace["plugins"] if isinstance(entry["source"], dict) and "url" in entry["source"]}
    found = []
    for repo, tag, commit in pins(pin_text):
        entry = sources.get(f"https://github.com/{repo}.git")
        if entry is None:
            found.append(f"{repo}: no marketplace entry has its url")
            continue
        for field, pinned in (("ref", tag), ("sha", commit)):
            if entry["source"].get(field) != pinned:
                found.append(f"{entry['name']}: {field} {entry['source'].get(field)} is not the pinned {pinned}")
    return found


def main(root):
    marketplace = json.loads((root / ".claude-plugin" / "marketplace.json").read_text())
    found = problems((root / "pins.txt").read_text(), marketplace)
    for problem in found:
        print(problem)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent))
