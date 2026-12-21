"""Installs locked skills libraries at project scope for Claude Code and the universal .agents folder only, through the skills
CLI pinned in this repo's package-lock.json, into the project given with --project (this repo by default).

With a library and a commit, adds that library's ready skills at that commit and records them in the project's
skills-lock.json: for mattpocock/skills and this repo, each skill folder its .claude-plugin/plugin.json publishes at that
commit. For this repo, every other library its skills-lock.json records at that commit is added first, each at its locked
commit. Any skill the lock records for that library that it no longer publishes is then removed. Without
them, restores exactly what the project's skills-lock.json records, and any of pstack's agents and docs the project lacks.
A skill another source already installs under the same name is refused unless the library declares a rename for it.
Every library is checked before any is added, so a refusal adds nothing.
pstack's agents and docs are copied by copy-pstack-glue.sh at the commit the skills come from. Every child runs with
list arguments and the short environment. In a project other than this repo, it keeps what it writes out of git through the
checkout's info/exclude and declares this repo's SessionStart hooks in the project's .claude/settings.local.json. When done, it prints the command that checks the installed skills'
references to another library's skills."""
import argparse
import json
import os
import pathlib
import re
import shlex
import subprocess
import sys
import urllib.error
import urllib.request
from typing import NamedTuple

THIS_REPO = pathlib.Path(__file__).resolve().parent.parent
THIS_LIBRARY = "IanDCarroll/skills"
sys.path.insert(0, str(THIS_REPO / "skills" / "engineering" / "skill-vetting"))
import plugin_list  # noqa: E402
from short_environment import short_environment  # noqa: E402

PSTACK_GLUE = THIS_REPO / "scripts" / "copy-pstack-glue.sh"
REFERENCE_CHECK = THIS_REPO / "scripts" / "cross_library_references.py"
AGENTS = ["--agent", "claude-code", "universal"]
EXCLUDED = ["/.agents/skills/", "/.claude/skills/", "/skills-lock.json", "/.claude/settings.local.json"]
"""What an install writes into a project, besides pstack's glue, kept out of git in any project but this repo, whose lock
is its release."""
SESSION_START = {"matcher": "startup|resume", "hooks": [
    {"type": "command", "command": f"python3 {shlex.quote(str(THIS_REPO / 'hooks' / 'check-installed-skills.py'))}"},
    {"type": "command", "command": f"bash {shlex.quote(str(THIS_REPO / 'hooks' / 'put-scanner-on-path.sh'))}"},
]}
"""The SessionStart hooks an install declares in another project's local settings, naming this clone's path."""
LISTED_NAME = re.compile(r"^│    (\S+)$", re.MULTILINE)
COLOR = re.compile(r"\x1b\[[0-9;]*m")


class Refused(Exception):
    pass


class LibraryAtCommit(NamedTuple):
    library: str
    commit: str


class PluginList:
    """A library whose .claude-plugin/plugin.json lists each published skill folder, named for its skill."""

    def folders(self, source, commit, shell):
        plugin = shell.fetch(plugin_url(source, commit))
        if plugin is None:
            raise Refused(f"{source} has no {plugin_list.PATH} at {commit}, so there is no list of published skills to add")
        try:
            return plugin_list.published_folders(plugin)
        except plugin_list.Unpublishable as unpublishable:
            raise Refused(str(unpublishable)) from unpublishable

    def names(self, source, folders, commit, project, shell):
        return [pathlib.PurePosixPath(folder).name for folder in folders]


class ReadyFolder(NamedTuple):
    """A library whose ready skills are every skill in one folder, named as the skills CLI lists them at the commit."""
    folder: str

    def folders(self, source, commit, shell):
        return [self.folder]

    def names(self, source, folders, commit, project, shell):
        return listed_names(shell.read(skills("add", f"{source}/{self.folder}#{commit}", "--list"), project))


class Library(NamedTuple):
    listing: PluginList | ReadyFolder
    renames: dict
    pstack_glue: bool
    bundle: bool = False


LIBRARIES = {
    "mattpocock/skills": Library(PluginList(), {}, pstack_glue=False),
    THIS_LIBRARY: Library(PluginList(), {}, pstack_glue=False, bundle=True),
    "NVIDIA/SkillSpector": Library(ReadyFolder("skills"), {}, pstack_glue=False),
    "cursor/plugins": Library(ReadyFolder("pstack"), {"tdd": "pstack-tdd", "teach": "pstack-teach"}, pstack_glue=True),
}
"""Each library this script installs: how its ready skills are listed, the renames it declares, whether pstack's agents
and docs come with it and whether every other library its own skills-lock.json records at the commit comes with it."""


def library(name):
    if name not in LIBRARIES:
        raise Refused(f"'{name}' has no ready folders listed; this script installs {', '.join(LIBRARIES)}")
    return LIBRARIES[name]


def checked_commit(commit):
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise Refused(f"'{commit}' is not a full commit; a tag or branch can move, so pass the 40-character commit")
    return commit


def listed_names(listing):
    names = LISTED_NAME.findall(COLOR.sub("", listing))
    if not names:
        raise Refused("the skills CLI listed no skills")
    return names


def installed_names(names, renames):
    """The name each published skill installs under, after the library's renames."""
    return [renames.get(name, name) for name in names]


def clashes(source, names, renames, installed):
    """A message for each name the library would install, after its renames, that another source already installs."""
    return [
        f"{source} would install {name!r}, which {installed[name]['source']} already installs under that name; declare a rename for it"
        for name in installed_names(names, renames)
        if installed.get(name, {}).get("source", source) != source
    ]


def unpublished(source, names, renames, installed):
    """Each skill the lock records for the library that it no longer publishes, so an upgrade leaves no skill behind."""
    publishing = installed_names(names, renames)
    return [name for name, entry in installed.items() if entry["source"] == source and name not in publishing]


def add_arguments(source, folders, commit, renames):
    if not renames:
        return [["add", f"{source}/{folder}#{commit}", "--skill", "*", *AGENTS, "--yes"] for folder in folders]
    whole = f"{source}/{folders[0]}#{commit}"
    return [["add", whole, "--skill", "*", "--exclude", *renames, *AGENTS, "--yes"]] + [
        ["add", whole, "--skill", name, "--rename", new_name, *AGENTS, "--yes"] for name, new_name in renames.items()
    ]


def skills(*arguments):
    """The locked skills CLI, run from this repo's node_modules wherever the project is."""
    return ["npx", "--no-install", "--prefix", str(THIS_REPO), "skills", *arguments]


def locked_skills(project):
    lock = project / "skills-lock.json"
    return json.loads(lock.read_text())["skills"] if lock.exists() else {}


def raw_url(source, commit, path):
    return f"https://raw.githubusercontent.com/{source}/{commit}/{path}"


def plugin_url(source, commit):
    return raw_url(source, commit, plugin_list.PATH)


def bundled(source, commit, shell):
    """Each other library the library's skills-lock.json records at the commit, at the commit it locks."""
    lock = json.loads(shell.fetch(raw_url(source, commit, "skills-lock.json")))["skills"]
    return sorted({LibraryAtCommit(entry["source"], entry["commit"]) for entry in lock.values() if entry["source"] != source})


def checked(source, commit, project, shell, installed):
    """The commands that add the library at the commit, refused if a name it would install clashes with one installed,
    and the names it installs."""
    checked_commit(commit)
    adding = library(source)
    folders = adding.listing.folders(source, commit, shell)
    shell.run(["npm", "ci", "--ignore-scripts", "--no-fund"], THIS_REPO)
    published = adding.listing.names(source, folders, commit, project, shell)
    found = clashes(source, published, adding.renames, installed)
    if found:
        raise Refused("\n".join(found))
    commands = [skills(*arguments) for arguments in add_arguments(source, folders, commit, adding.renames)]
    commands += [skills("remove", name, "--yes") for name in unpublished(source, published, adding.renames, installed)]
    if adding.pstack_glue:
        commands.append(["bash", str(PSTACK_GLUE), commit])
    return commands, installed_names(published, adding.renames)


def checked_additions(additions, project, shell):
    """The commands that add each library, checked in turn against the project's lock and the names the ones before claim."""
    installed = locked_skills(project)
    commands = []
    for addition in additions:
        adding, names = checked(addition.library, addition.commit, project, shell, installed)
        commands += adding
        installed.update({name: {"source": addition.library} for name in names})
    return commands


def restore(project, shell):
    shell.run(["npm", "ci", "--ignore-scripts", "--no-fund"], THIS_REPO)
    shell.run(skills("install", "--frozen-lockfile", *AGENTS), project)
    for commit in sorted({entry["commit"] for entry in locked_skills(project).values() if entry["source"] == "cursor/plugins"}):
        shell.run(["bash", str(PSTACK_GLUE), "--missing", commit], project)


def excluded(project, shell):
    """EXCLUDED, then each path pstack's glue script says it writes, anchored at the project's root."""
    return EXCLUDED + [f"/{path}" for path in shell.read(["bash", str(PSTACK_GLUE), "--paths"], project).split()]


def exclude(project, shell):
    """Appends each excluded line the checkout's info/exclude lacks, which git reads and never commits. Git names the
    file, since .git is a file in a worktree or submodule."""
    path = project / shell.read(["git", "rev-parse", "--git-path", "info/exclude"], project).strip()
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = path.read_text().splitlines() if path.exists() else []
    path.write_text("".join(f"{line}\n" for line in lines + [line for line in excluded(project, shell) if line not in lines]))


def declare_session_start(project):
    """Adds SESSION_START to the project's .claude/settings.local.json, which stays on this machine, unless it is there,
    keeping everything else in the file."""
    path = project / ".claude" / "settings.local.json"
    settings = json.loads(path.read_text()) if path.exists() else {}
    session_start = settings.setdefault("hooks", {}).setdefault("SessionStart", [])
    if SESSION_START not in session_start:
        session_start.append(SESSION_START)
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(settings, indent=2) + "\n")


def install(addition, project, shell):
    """Adds the library at its commit, or restores the lock when there is no addition."""
    if addition:
        additions = [addition]
        if library(addition.library).bundle:
            additions = [*bundled(addition.library, checked_commit(addition.commit), shell), addition]
        for command in checked_additions(additions, project, shell):
            shell.run(command, project)
    else:
        restore(project, shell)
    if project != THIS_REPO:
        exclude(project, shell)
        declare_session_start(project)
    shell.say(f"install-skills: check the installed skills' references to another library's skills from the project with: python3 {REFERENCE_CHECK}")


class Shell:
    def fetch(self, url):
        try:
            with urllib.request.urlopen(url) as response:
                return response.read().decode("utf-8")
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            raise

    def run(self, command, cwd):
        subprocess.run(command, cwd=cwd, env=short_environment(os.environ), check=True)

    def read(self, command, cwd):
        return subprocess.run(command, cwd=cwd, env=short_environment(os.environ), check=True, capture_output=True, text=True).stdout

    def say(self, line):
        print(line)


def main(argv):
    parser = argparse.ArgumentParser(description="Installs locked third-party skills at project scope.")
    parser.add_argument("library", nargs="?", help="the library to add, such as mattpocock/skills; leave out to restore the lock")
    parser.add_argument("commit", nargs="?", help="the library's 40-character commit")
    parser.add_argument("--project", type=pathlib.Path, default=THIS_REPO, help="the project to install into (this repo by default)")
    options = parser.parse_args(argv)
    if (options.library is None) != (options.commit is None):
        parser.error("pass a library and its commit together, or neither to restore the lock")
    try:
        install(LibraryAtCommit(options.library, options.commit) if options.library else None, options.project.resolve(), Shell())
    except Refused as refused:
        print(f"install-skills: {refused}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
