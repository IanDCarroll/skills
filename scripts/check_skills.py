"""Checks every SKILL.md under skills/ for the front matter the repo relies on:
a name matching its folder, a description, a known metadata.status, and a
metadata.builds-on source that skills-lock.json locks."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from skill_front_matter import builds_on, front_matter

STATUSES = ("stub", "draft", "ready")


def problems(path, locked_sources):
    fields = front_matter(pathlib.Path(path).read_text())
    if fields is None:
        return ["no front matter"]
    found = []
    folder = pathlib.Path(path).parent.name
    if not fields.get("name"):
        found.append("no name")
    elif fields["name"] != folder:
        found.append(f"name '{fields['name']}' is not the folder name '{folder}'")
    if not fields.get("description"):
        found.append("no description")
    status = fields.get("metadata.status")
    if not status:
        found.append("no metadata.status")
    elif status not in STATUSES:
        found.append(f"status '{status}' is not one of {', '.join(STATUSES)}")
    base, _ = builds_on(fields)
    if base and base not in locked_sources:
        found.append(f"builds on '{base}', which skills-lock.json does not lock")
    return found


def main(root):
    failed = False
    locked_sources = {entry["source"] for entry in json.loads(pathlib.Path(root, "skills-lock.json").read_text())["skills"].values()}
    for path in sorted(pathlib.Path(root, "skills").rglob("SKILL.md")):
        if "node_modules" in path.parts:
            continue
        for problem in problems(path, locked_sources):
            print(f"{path.relative_to(root)}: {problem}")
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(pathlib.Path(__file__).resolve().parent.parent))
