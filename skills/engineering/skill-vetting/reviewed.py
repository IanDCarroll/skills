"""What the user reviewed, in one file: the libraries vetted, the rule categories and conditions that pass, each reviewed finding,
and each construct known to make SkillSpector give up while being harmless. It is read with a strict schema: every field but a
reason and a construct's match is checked by its shape and an unknown field fails, so only those are prose for the vet to scan."""
import json
import pathlib
import re

from extract_units import JSON_STRING, Unit, line_at

HERE = pathlib.Path(__file__).resolve().parent
FILE = HERE / "reviewed.json"
IN_THIS_REPO = "skills/engineering/skill-vetting/reviewed.json"
"""Where the file sits in this repo's own export, which the own-library vet reads by this schema in place of SkillSpector."""


def pattern(expression):
    compiled = re.compile(expression)
    return lambda value: isinstance(value, str) and compiled.fullmatch(value) is not None


def regular_expression(value):
    try:
        re.compile(value)
    except (re.error, TypeError):
        return False
    return True


def reason(value):
    return isinstance(value, str) and value.strip() != ""


PATH = r"[\w.@+-]+(?:/[\w.@+-]+)*"
REPO = pattern(r"[\w.-]+/[\w.-]+")
FOLDER = lambda value: value is None or pattern(PATH)(value)  # noqa: E731
RULE = pattern(r"[A-Z][A-Z0-9_]*")
REVIEWER = pattern("the user")

SECTIONS = {
    "libraries": {"repo": REPO, "commit": pattern("[0-9a-f]{40}"), "folder": FOLDER},
    "categories": {"rule": RULE, "reason": reason, "reviewed_by": REVIEWER},
    "conditions": {"rule": RULE, "condition": pattern("named_skill_in_library"), "reason": reason, "reviewed_by": REVIEWER},
    "findings": {"repo": REPO, "folder": FOLDER, "rule": RULE, "file": pattern(PATH), "lines": pattern(r"\d+(?:-\d+)?"), "sha256": pattern("[0-9a-f]{64}"), "verdict": pattern("false_positive|accepted"), "reason": reason},
    "constructs": {"name": pattern("[a-z0-9-]+"), "match": regular_expression, "reason": reason, "handled_by": pattern("our parser|SkillSpector")},
}


def check(records):
    """Raises ValueError naming the first section, entry or field out of shape."""
    if not isinstance(records, dict) or set(records) != set(SECTIONS):
        raise ValueError(f"reviewed file sections must be exactly {sorted(SECTIONS)}, not {sorted(records) if isinstance(records, dict) else records!r}")
    for section, fields in SECTIONS.items():
        if not isinstance(records[section], list):
            raise ValueError(f"{section} must be a list")
        for number, entry in enumerate(records[section]):
            if not isinstance(entry, dict) or set(entry) != set(fields):
                raise ValueError(f"{section}[{number}] must have exactly the fields {sorted(fields)}, not {sorted(entry) if isinstance(entry, dict) else entry!r}")
            wrong = [name for name, shape in fields.items() if not shape(entry[name])]
            if wrong:
                raise ValueError(f"{section}[{number}] {wrong[0]} is out of shape")


def no_repeated_keys(pairs):
    keys = [key for key, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError(f"a key is repeated among {keys}")
    return dict(pairs)


def refuse_constant(name):
    raise ValueError(f"{name} is not JSON")


def parsed(text):
    return json.loads(text, object_pairs_hook=no_repeated_keys, parse_constant=refuse_constant)


def load(path=FILE):
    records = parsed(path.read_text(encoding="utf-8"))
    check(records)
    return records


KEY_COLON = re.compile(r"\s*:")
PROSE_FIELDS = ("reason", "match")
"""The fields whose shape is no guard: a reason takes any prose, and almost any prose compiles as a regular expression."""


def prose_units(text):
    """Each prose field's value at its line. Outside its strings a JSON document holds no quote, so a string followed by a colon is a key."""
    units, after_prose_key = [], False
    for match in JSON_STRING.finditer(text):
        is_key = KEY_COLON.match(text, match.end()) is not None
        if after_prose_key and not is_key:
            units.append(Unit(line_at(text, match.start()), json.loads(match.group())))
        after_prose_key = is_key and json.loads(match.group()) in PROSE_FIELDS
    return units
