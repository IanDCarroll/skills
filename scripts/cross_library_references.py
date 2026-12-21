"""Checks that every installed skill's reference to another library's skill has a reviewed verdict.

A reference is a relative link to a skill's SKILL.md, /name, or "the **name** skill", and it lands on the
skill installed under that name, whose library is its skills-lock.json source. A reviewed reference is
recorded with its file, line and a SHA-256 of that line, never the text, so a new or changed reference
holds until it is reviewed. In a project other than this repo, the verdicts this repo records at the release commit, the
commit the project's skills-lock.json records for this repo's skills, count too. A reference to a skill of the library a skill declares in its
metadata.builds-on is intended, and needs no verdict.

cross_library_references.py                  check the install in .agents/skills
cross_library_references.py record FILE LINE --verdict {intended,accepted} --reason TEXT"""
import argparse
import hashlib
import json
import pathlib
import posixpath
import re
import sys
from dataclasses import dataclass

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import install_skills
from skill_front_matter import builds_on, front_matter

LINK = re.compile(r"\]\(([^)#\s]+)\)")
NAMED = {
    "slash": re.compile(r"(?<![\w./-])/([a-z0-9][a-z0-9-]*)(?![\w/-])"),
    "bold": re.compile(r"the \*\*([a-z0-9-]+)\*\* skill"),
}


@dataclass(frozen=True)
class Reference:
    file: str
    line: int
    form: str
    target: str
    source: str
    target_source: str
    sha256: str
    on_base: bool


def digest(line):
    """What a record keeps of a reference's line: its SHA-256, so a changed line comes back for review."""
    return hashlib.sha256(line.encode("utf-8")).hexdigest()


def linked_skill(file, link):
    match = re.fullmatch(r"([^/]+)/SKILL\.md", posixpath.normpath(posixpath.join(posixpath.dirname(file), link)))
    return match and match[1]


def named_skills(file, line):
    yield from (("link", linked_skill(file, link)) for link in LINK.findall(line))
    for form, pattern in NAMED.items():
        yield from ((form, name) for name in pattern.findall(line))


def is_on_base(installed, skill, target_source, target):
    """Whether the target is one of the skills the skill names in its metadata.builds-on, from the library it names there."""
    source, skills = builds_on(front_matter(installed.get(f"{skill}/SKILL.md", "")) or {})
    return target_source == source and target in skills


def references(installed, lock):
    """Each reference to an installed skill, in the reference forms only: a relative link to its SKILL.md, /name, or "the **name** skill".
    A skill the lock does not record is left to the lock check, which reports it as untracked."""
    return [
        Reference(file, number, form, target, lock[skill]["source"], lock[target]["source"], digest(line), is_on_base(installed, skill, lock[target]["source"], target))
        for file, text in installed.items()
        for skill in [file.split("/")[0]]
        if skill in lock
        for number, line in enumerate(text.splitlines(), 1)
        for form, target in named_skills(file, line)
        if target in lock
    ]


def key(reference):
    return (reference["file"], reference["line"], reference["form"], reference["target"], reference["sha256"])


def held(references, records):
    """Each reference that reaches another library's skill with no recorded verdict for its line as it is now."""
    reviewed = {key(record) for record in records}
    return [reference for reference in references if reference.source != reference.target_source and not reference.on_base and key(vars(reference)) not in reviewed]


def record(references, file, line, verdict, reason):
    """The records for each reference at a file's line that reaches another library's skill."""
    return [
        {"file": file, "line": line, "form": reference.form, "target": reference.target, "sha256": reference.sha256, "verdict": verdict, "reason": reason}
        for reference in held(references, [])
        if (reference.file, reference.line) == (file, line)
    ]


RECORDS = "cross-library-references.json"
VERDICTS = ("intended", "accepted")


def installed_text(root):
    skills = root / ".agents" / "skills"
    return {path.relative_to(skills).as_posix(): path.read_text() for path in sorted(skills.rglob("*.md"))}


def install_references(root):
    return references(installed_text(root), json.loads((root / "skills-lock.json").read_text())["skills"])


def read_records(root):
    path = root / RECORDS
    return json.loads(path.read_text())["reviewed_references"] if path.exists() else []


def release_records(root, fetch):
    """The records this repo keeps at each release commit the project's lock records, none in this repo itself."""
    if root == install_skills.THIS_REPO:
        return []
    lock = json.loads((root / "skills-lock.json").read_text())["skills"].values()
    releases = sorted({entry["commit"] for entry in lock if entry["source"] == install_skills.THIS_LIBRARY})
    fetched = [fetch(install_skills.raw_url(install_skills.THIS_LIBRARY, commit, RECORDS)) for commit in releases]
    return [record for text in fetched if text for record in json.loads(text)["reviewed_references"]]


def check(root, fetch):
    unreviewed = held(install_references(root), read_records(root) + release_records(root, fetch))
    for reference in unreviewed:
        print(
            f"UNREVIEWED {reference.file}:{reference.line} {reference.form} {reference.target}: "
            f"a {reference.source} skill reaches {reference.target_source}'s {reference.target}. Review it, then record the verdict with "
            f"`python3 {pathlib.Path(__file__).resolve()} record {reference.file} {reference.line} --verdict {{{','.join(VERDICTS)}}} --reason TEXT`",
            file=sys.stderr,
        )
    return 1 if unreviewed else 0


def record_verdict(root, arguments):
    recorded = record(install_references(root), arguments.file, arguments.line, arguments.verdict, arguments.reason)
    if not recorded:
        sys.exit(f"{arguments.file}:{arguments.line} holds no reference to another library's skill; check the line the check printed")
    (root / RECORDS).write_text(json.dumps({"reviewed_references": read_records(root) + recorded}, indent=2) + "\n")
    print(f"RECORDED {arguments.file}:{arguments.line} {arguments.verdict}: {arguments.reason}")
    return 0


def main(argv, root, fetch):
    if not argv:
        return check(root, fetch)
    parser = argparse.ArgumentParser(description="Records the verdict on a line's references to another library's skills.")
    parser.add_argument("command", choices=("record",))
    parser.add_argument("file", help="the file, as the check prints it, under .agents/skills")
    parser.add_argument("line", type=int, help="the line's number, as the check prints it")
    parser.add_argument("--verdict", required=True, choices=VERDICTS, help="intended: the other library's skill is the one meant; accepted: it is not, and the user accepts that")
    parser.add_argument("--reason", required=True, help="why")
    return record_verdict(root, parser.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], pathlib.Path.cwd(), install_skills.Shell().fetch))
