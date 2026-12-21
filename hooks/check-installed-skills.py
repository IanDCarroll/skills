"""Keeps a repo's project skills matching its skills-lock.json at session start.

A Claude Code SessionStart hook. It reads the hook's JSON payload on stdin and
checks the project in its cwd with the skills CLI pinned in this repo's
package-lock.json. Skills the lock records but the project lacks are restored
with a frozen install, and so are any of pstack's agents and docs the project
lacks, at the commit the lock records. Any other difference from the lock, and any installed
skill's unreviewed reference to another library's skill, becomes a warning that says how to fix
it, shown to the user and to Claude. It never blocks the
session: it always exits 0."""
import json
import os
import pathlib
import subprocess
import sys

THIS_REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(THIS_REPO / "skills" / "engineering" / "skill-vetting"))
from short_environment import short_environment  # noqa: E402

SKILLS_COMMAND = f"DO_NOT_TRACK=1 npx --no-install --prefix {THIS_REPO} skills"


def skills(project, *arguments):
    return subprocess.run(
        ["npx", "--no-install", "--prefix", str(THIS_REPO), "skills", *arguments],
        cwd=project,
        env=short_environment(os.environ),
        capture_output=True,
        text=True,
    )


class SkillsCliFailed(Exception):
    pass


def installed(project):
    listing = skills(project, "list", "--json", "--project")
    if listing.returncode != 0:
        raise SkillsCliFailed(listing.stderr.strip() or listing.stdout.strip())
    return json.loads(listing.stdout)


def drift_warnings(listed):
    warnings = []
    differing = [skill for skill in listed if skill["status"] in ("modified", "missing")]
    if differing:
        names = ", ".join(f"{skill['name']} ({skill['status']})" for skill in differing)
        warnings.append(f"Project skills differ from skills-lock.json: {names}. Restore the locked copies with `{SKILLS_COMMAND} install --frozen-lockfile --force --agent claude-code universal`.")
    for skill in listed:
        if skill["status"] == "untracked":
            name = skill["name"]
            warnings.append(f"Project skill {name} (untracked) is not in skills-lock.json. Remove it with `{SKILLS_COMMAND} remove {name} --yes`, or vet it and add it to the lock.")
    return warnings


def report(warnings):
    if warnings:
        message = "\n".join(warnings)
        print(json.dumps({"systemMessage": message, "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": message}}))


def project_warnings(project):
    if not (project / "skills-lock.json").is_file():
        return []
    try:
        warnings = locked_skills_warnings(project)
    except SkillsCliFailed as failure:
        warnings = [f"The skills CLI could not list this project's skills: {failure}. Install the pinned CLI with `npm ci --ignore-scripts --no-fund` in {THIS_REPO}."]
    return warnings + pstack_glue_warnings(project) + cross_library_warnings(project)


def cross_library_warnings(project):
    check = subprocess.run(["python3", str(THIS_REPO / "scripts" / "cross_library_references.py")], cwd=project, capture_output=True, text=True)
    if check.returncode == 0:
        return []
    return [f"Installed skills reach another library's skills without a reviewed verdict:\n{check.stderr.strip()}"]


def pstack_glue_warnings(project):
    locked = json.loads((project / "skills-lock.json").read_text())["skills"].values()
    commits = {skill["commit"] for skill in locked if skill["source"] == "cursor/plugins"}
    warnings = []
    for commit in commits:
        restore = subprocess.run(["bash", str(THIS_REPO / "scripts" / "copy-pstack-glue.sh"), "--missing", commit], cwd=project, capture_output=True, text=True)
        if restore.returncode != 0:
            warnings.append(f"Restoring pstack's agents and docs at {commit} failed: {restore.stderr.strip()}")
    return warnings


def locked_skills_warnings(project):
    warnings = []
    listed = installed(project)
    if any(skill["status"] == "missing" for skill in listed):
        restore = skills(project, "install", "--frozen-lockfile", "--agent", "claude-code", "universal")
        if restore.returncode != 0:
            warnings.append(f"Restoring project skills from skills-lock.json failed: {restore.stderr.strip() or restore.stdout.strip()}")
        listed = installed(project)
    return warnings + drift_warnings(listed)


def main():
    project = pathlib.Path(json.load(sys.stdin)["cwd"])
    report(project_warnings(project))


main()
