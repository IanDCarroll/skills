"""Checks every SKILL.md under skills/ for the front matter the repo relies on:
a name matching its folder, a description and a known metadata.status."""
import pathlib
import sys

STATUSES = ("stub", "draft", "ready")


def front_matter(text):
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return None
    fields, parent = {}, None
    for line in lines[1:]:
        if line.strip() == "---":
            return fields
        if not line.strip():
            continue
        key, _, value = line.strip().partition(":")
        if line.startswith((" ", "\t")) and parent:
            fields[f"{parent}.{key}"] = value.strip()
        else:
            parent = key if not value.strip() else None
            fields[key] = value.strip()
    return None


def problems(path):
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
    return found


def skill_files(root):
    return [p for p in sorted(pathlib.Path(root, "skills").rglob("SKILL.md")) if "node_modules" not in p.parts]


def duplicate_names(root):
    """A skill's tools folder is named after it, so names must be unique across buckets."""
    folders = {}
    for path in skill_files(root):
        folders.setdefault(path.parent.name, []).append(path.parent.relative_to(root).as_posix())
    return [f"{name} is the name of more than one skill: {', '.join(places)}"
            for name, places in sorted(folders.items()) if len(places) > 1]


def main(root):
    failed = False
    for path in skill_files(root):
        for problem in problems(path):
            print(f"{path.relative_to(root)}: {problem}")
            failed = True
    for problem in duplicate_names(root):
        print(problem)
        failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(pathlib.Path(__file__).resolve().parent.parent))
