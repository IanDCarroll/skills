"""Reads a SKILL.md's front matter, shared by check_skills.py and cross_library_references.py."""


def front_matter(text):
    """The front matter's fields, a nested field keyed by its parent's name and its own, as metadata.status."""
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


def builds_on(fields):
    """The library a skill builds on and the skills of it the skill uses, from metadata.builds-on: "source: skill, skill"."""
    source, _, skills = fields.get("metadata.builds-on", "").strip('"').partition(":")
    return source.strip(), {skill.strip() for skill in skills.split(",") if skill.strip()}
