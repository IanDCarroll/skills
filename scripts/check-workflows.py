"""Checks the repo's GitHub Actions workflows and Dependabot config for the
supply-chain rules the repo relies on: actions pinned to a commit, a read-only
token by default, no pull_request_target, checkouts that do not keep the token,
and Dependabot watching the actions and every skill's lockfile."""
import pathlib
import re
import sys

USES = re.compile(r"^\s*-?\s*uses:\s*[\"']?([^\s#\"']+)", re.M)
STEP = re.compile(r"^(\s*)-\s")
PINNED = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$")


def steps(text):
    """Each list item that holds a uses: line, with the lines indented under it."""
    lines = text.splitlines()
    found = []
    for i, line in enumerate(lines):
        if not USES.match(line):
            continue
        start = i
        while start >= 0 and not STEP.match(lines[start]):
            start -= 1
        if start < 0:
            continue
        indent = len(STEP.match(lines[start]).group(1))
        end = i + 1
        while end < len(lines) and (not lines[end].strip() or len(lines[end]) - len(lines[end].lstrip()) > indent):
            end += 1
        found.append("\n".join(lines[start:end]))
    return found


def workflow_problems(name, text):
    problems = []
    for action in USES.findall(text):
        if not action.startswith("./") and not PINNED.match(action):
            problems.append(f"{name}: {action} is not pinned to a full commit SHA")
    if not re.search(r"^permissions:", text, re.M):
        problems.append(f"{name}: has no top-level permissions block, so its token gets the repo's default rights")
    if re.search(r"\bpull_request_target\b", text):
        problems.append(f"{name}: uses pull_request_target, which runs pull request code with the repo's secrets")
    kept = sum(1 for step in steps(text)
               if re.search(r"uses:\s*[\"']?actions/checkout@", step)
               and not re.search(r"persist-credentials:\s*[\"']?false\b", step))
    if kept > 0:
        problems.append(f"{name}: {kept} checkout step(s) keep the token on disk; set persist-credentials: false")
    return problems


def dependabot_problems(skill_dirs, config):
    if config is None:
        return [".github/dependabot.yml is missing"]
    problems = []
    if not re.search(r"package-ecosystem:\s*\"?github-actions\"?", config):
        problems.append("dependabot.yml: does not watch the workflows' actions (package-ecosystem: github-actions)")
    for skill in skill_dirs:
        if not re.search(rf"directory:\s*\"?/{re.escape(skill)}\"?\s*$", config, re.M):
            problems.append(f"dependabot.yml: does not watch {skill}'s lockfile (directory: /{skill})")
    return problems


def repo_problems(root):
    problems = []
    for workflow in sorted((root / ".github" / "workflows").glob("*.y*ml")):
        problems += workflow_problems(workflow.name, workflow.read_text())
    skills = sorted(lock.parent.relative_to(root).as_posix() for lock in (root / "skills").glob("*/*/package-lock.json"))
    config = root / ".github" / "dependabot.yml"
    problems += dependabot_problems(skills, config.read_text() if config.exists() else None)
    return problems


def main(root):
    problems = repo_problems(root)
    for problem in problems:
        print(problem, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(pathlib.Path(__file__).resolve().parent.parent))
