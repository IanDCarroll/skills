"""Canaries for the skills CLI problems scripts/install_skills.py works around, run against the CLI package-lock.json locks.

Each library is a local fixture: the CLI adds it from a folder, and the install script reaches it through a shell that
fetches from the fixtures and runs the CLI on them, and a curl stub for the pstack glue."""
import json
import os
import pathlib
import posixpath
import re
import subprocess
import sys
import tempfile
import unittest

from fixed_at_the_source import fixed_at_the_source

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cross_library_references  # noqa: E402
import install_skills  # noqa: E402
SKILLS_CLI = ROOT / "node_modules" / ".bin" / "skills"
COMMIT = "0123456789abcdef0123456789abcdef01234567"
CURL_STUB = """#!/usr/bin/env bash
output= url=
while [ $# -gt 0 ]; do
  case "$1" in
    -o) output="$2"; shift 2 ;;
    -*) shift ;;
    *) url="$1"; shift ;;
  esac
done
IFS=/ read -r owner repo commit within <<<"${url#https://raw.githubusercontent.com/}"
file="$FIXTURES/$owner/$repo/$within"
[ -f "$file" ] || exit 22
if [ -n "$output" ]; then
  mkdir -p "$(dirname "$output")"
  cp "$file" "$output"
else
  cat "$file"
fi
"""
PSTACK_DOCS = (
    "README.md",
    "docs/harness/claude-code.md",
    "docs/guide/README.md",
    *(f"docs/guide/{page}.md" for page in ("01-setup", "02-poteto-mode", "03-understand", "04-design", "05-build-and-clean", "06-verify-and-ship", "07-overnight", "08-principles", "09-make-it-yours", "10-recipes-and-pitfalls")),
)
LINKED_FILE = re.compile(r"\]\(([^)#\s]+)\)")
NAMED_AGENT = re.compile(r'subagent_type: "([a-z-]+)"')


def skill(name, description, body=""):
    return f"---\nname: {name}\ndescription: {description}\n---\n\n# {name}\n\n{body}"


def write_tree(root, files):
    for path, text in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text)


MATT_POCOCK_TDD = "Matt Pocock's test-driven development."
PSTACK_TDD = "pstack's test-driven development."


def matt_pocock_library(fixtures):
    """Matt Pocock's library as its plugin.json publishes it: one ready skill, and a deprecated one it does not publish."""
    write_tree(fixtures / "mattpocock" / "skills", {
        ".claude-plugin/plugin.json": json.dumps({"name": "mattpocock-skills", "skills": ["./skills/engineering/tdd"]}),
        "skills/engineering/tdd/SKILL.md": skill("tdd", MATT_POCOCK_TDD),
        "skills/deprecated/old/SKILL.md": skill("old", "A deprecated skill."),
    })


def pstack_library(fixtures):
    """pstack laid out as at its locked commit: skills that link its docs and name its agents, with the docs and agents beside them."""
    write_tree(fixtures / "cursor" / "plugins" / "pstack", {
        "skills/tdd/SKILL.md": skill("tdd", PSTACK_TDD),
        "skills/teach/SKILL.md": skill("teach", "pstack's teaching."),
        "skills/poteto-help/SKILL.md": skill("poteto-help", "Help with pstack.", "See [guide page 1](../../docs/guide/01-setup.md) and the [README](../../README.md).\n"),
        "skills/no-comments/SKILL.md": skill("no-comments", "Remove comments.", 'Spawn `Task` with `subagent_type: "comment-sicko"`.\n'),
        "agents/comment-sicko.md": "comment-sicko\n",
        "agents/poteto-agent.md": "poteto-agent\n",
        **{doc: f"{doc}\n" for doc in PSTACK_DOCS},
    })


def run(command, project, fixtures, path=None):
    environment = {**os.environ, "HOME": str(project / "home"), "DO_NOT_TRACK": "1", "NO_COLOR": "1", "FIXTURES": str(fixtures), "SKILLS_CLI": str(SKILLS_CLI)}
    if path:
        environment["PATH"] = f"{path}:{os.environ['PATH']}"
    finished = subprocess.run(command, cwd=project, env=environment, capture_output=True, text=True)
    if finished.returncode != 0:
        raise AssertionError(f"{' '.join(map(str, command))} exited {finished.returncode}:\n{finished.stdout}\n{finished.stderr}")
    return finished.stdout


def add_with_the_cli(project, fixtures, folder):
    """The CLI's own add, from a local folder, with no workaround."""
    run([SKILLS_CLI, "add", fixtures / folder, "--skill", "*", "--agent", "claude-code", "universal", "--yes"], project, fixtures)


LOCKED_SOURCE = re.compile(r"([^/#]+/[^/#]+)/?([^#]*)#[0-9a-f]{40}")


class FixtureShell:
    """The install script's shell, reaching the fixtures: a fetch reads the fixture file, the skills CLI adds a fixture
    folder for each source at a commit, the CLI needs no install, and the pstack glue fetches through a curl stub."""

    def __init__(self, project, fixtures):
        self.project, self.fixtures = project, fixtures
        self.stubs = project / "stubs"
        self.stubs.mkdir()
        (self.stubs / "curl").write_text(CURL_STUB)
        (self.stubs / "curl").chmod(0o755)

    def fetch(self, url):
        owner, repo, _, within = url.removeprefix("https://raw.githubusercontent.com/").split("/", 3)
        file = self.fixtures / owner / repo / within
        return file.read_text() if file.is_file() else None

    def command(self, command):
        prefix = install_skills.skills()
        if command[:len(prefix)] != prefix:
            return command
        sources = [LOCKED_SOURCE.fullmatch(argument) for argument in command[len(prefix):]]
        return [SKILLS_CLI, *(self.fixtures / found[1] / found[2] if found else argument for found, argument in zip(sources, command[len(prefix):]))]

    def run(self, command, cwd):
        if command[0] != "npm":
            run(self.command(command), cwd, self.fixtures, path=self.stubs)

    def read(self, command, cwd):
        return run(self.command(command), cwd, self.fixtures)

    def say(self, line):
        pass


def install_through_the_glue(project, fixtures, library):
    """scripts/install_skills.py and the pstack glue it calls, reaching the fixtures through FixtureShell."""
    install_skills.install(install_skills.LibraryAtCommit(library, COMMIT), project, FixtureShell(project, fixtures))


def installed_skills(project):
    return {path.parent.name: path.read_text() for path in (project / ".agents" / "skills").glob("*/SKILL.md")}


def installed_descriptions(project):
    return {re.search(r"^description: (.*)$", text, re.MULTILINE)[1] for text in installed_skills(project).values()}


def installed_paths(project):
    return [path.relative_to(project).as_posix() for path in project.rglob("*") if path.is_file()]


def unresolved(project, references):
    """Each pstack path a skill refers to that no installed file holds, wherever the project keeps it."""
    paths = installed_paths(project)
    wanted = {reference for name, text in installed_skills(project).items() for reference in references(name, text)}
    return sorted(reference for reference in wanted if not any(path.endswith("/" + reference) for path in paths))


def linked_files(name, text):
    return [posixpath.normpath(f"skills/{name}/{link}") for link in LINKED_FILE.findall(text)]


def named_agents(name, text):
    return [f"agents/{agent}.md" for agent in NAMED_AGENT.findall(text)]


def lock_entries_for(project, name):
    entries = json.loads((project / "skills-lock.json").read_text())["skills"]
    return [key for key, entry in entries.items() if entry.get("skillName", key) == name]


class CanaryTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.fixtures = pathlib.Path(folder.name) / "fixtures"
        self.project = pathlib.Path(folder.name) / "project"
        subprocess.run(["git", "init", "-q", str(self.project)], check=True)
        (self.project / "home").mkdir()
        matt_pocock_library(self.fixtures)
        pstack_library(self.fixtures)


class PstackDocsOutsideThePackage(CanaryTestCase):
    def test_the_cli_installs_a_pstack_skill_that_links_a_file_it_does_not_install(self):
        add_with_the_cli(self.project, self.fixtures, "cursor/plugins/pstack")

        self.assertNotEqual(
            unresolved(self.project, linked_files),
            [],
            fixed_at_the_source("test_the_glue_installs_every_file_a_pstack_skill_links", "the docs fetch in scripts/copy-pstack-glue.sh"),
        )

    def test_the_glue_installs_every_file_a_pstack_skill_links(self):
        install_through_the_glue(self.project, self.fixtures, "cursor/plugins")

        self.assertEqual(unresolved(self.project, linked_files), [])


class AgentsTheCliDoesNotInstall(CanaryTestCase):
    def test_the_cli_installs_a_pstack_skill_that_names_an_agent_it_does_not_install(self):
        add_with_the_cli(self.project, self.fixtures, "cursor/plugins/pstack")

        self.assertNotEqual(
            unresolved(self.project, named_agents),
            [],
            fixed_at_the_source("test_the_glue_installs_every_agent_a_pstack_skill_names", "the agents copy in scripts/copy-pstack-glue.sh"),
        )

    def test_the_glue_installs_every_agent_a_pstack_skill_names(self):
        install_through_the_glue(self.project, self.fixtures, "cursor/plugins")

        self.assertEqual(unresolved(self.project, named_agents), [])


class TwoSourcesShippingTheSameSkillName(CanaryTestCase):
    def setUp(self):
        super().setUp()
        add_with_the_cli(self.project, self.fixtures, "mattpocock/skills/skills/engineering/tdd")

    def test_the_cli_replaces_an_installed_skill_with_another_source_s_skill_of_the_same_name(self):
        add_with_the_cli(self.project, self.fixtures, "cursor/plugins/pstack")

        self.assertNotIn(
            MATT_POCOCK_TDD,
            installed_descriptions(self.project),
            fixed_at_the_source("test_the_glue_installs_both_sources_skills_of_the_same_name", "the renames and the name-collision guard in scripts/install_skills.py"),
        )

    def test_the_glue_installs_both_sources_skills_of_the_same_name(self):
        install_through_the_glue(self.project, self.fixtures, "cursor/plugins")

        self.assertEqual({MATT_POCOCK_TDD, PSTACK_TDD} - installed_descriptions(self.project), set())


    def test_the_cli_s_lock_holds_one_entry_for_a_name_two_sources_ship(self):
        add_with_the_cli(self.project, self.fixtures, "cursor/plugins/pstack")

        self.assertEqual(
            len(lock_entries_for(self.project, "tdd")),
            1,
            fixed_at_the_source("test_the_glue_s_lock_holds_an_entry_for_each_source_of_a_name", "the renames and the name-collision guard in scripts/install_skills.py"),
        )

    def test_the_glue_s_lock_holds_an_entry_for_each_source_of_a_name(self):
        install_through_the_glue(self.project, self.fixtures, "cursor/plugins")

        self.assertEqual(len(lock_entries_for(self.project, "tdd")), 2)


class SkillsOutsidePluginJson(CanaryTestCase):
    def test_the_cli_installs_a_skill_plugin_json_does_not_publish(self):
        add_with_the_cli(self.project, self.fixtures, "mattpocock/skills")

        self.assertNotEqual(
            set(installed_skills(self.project)),
            {"tdd"},
            fixed_at_the_source("test_the_glue_installs_only_the_skills_plugin_json_publishes", "the plugin.json read in scripts/install_skills.py"),
        )

    def test_the_glue_installs_only_the_skills_plugin_json_publishes(self):
        install_through_the_glue(self.project, self.fixtures, "mattpocock/skills")

        self.assertEqual(set(installed_skills(self.project)), {"tdd"})


REFERS_TO_TDD = "Run `/tdd`.\nSee [tdd](../tdd/SKILL.md).\nSee the **tdd** skill.\n"


def libraries_that_each_publish_tdd(fixtures):
    """Two libraries that each publish tdd and refer to it in every reference form: one keeps its names, and the other installs its tdd renamed."""
    for library in ("one", "two"):
        write_tree(fixtures / library, {
            "skills/tdd/SKILL.md": skill("tdd", f"Library {library}'s test-driven development."),
            f"skills/{library}-guide/SKILL.md": skill(f"{library}-guide", f"Library {library}'s guide.", REFERS_TO_TDD),
        })


def rename_with_the_cli(project, fixtures):
    """The CLI's own add and rename, with no workaround: library one as published, library two with its tdd renamed."""
    run([SKILLS_CLI, "add", fixtures / "one", "--skill", "*", "--agent", "claude-code", "universal", "--yes"], project, fixtures)
    run([SKILLS_CLI, "add", fixtures / "two", "--skill", "*", "--exclude", "tdd", "--agent", "claude-code", "universal", "--yes"], project, fixtures)
    run([SKILLS_CLI, "add", fixtures / "two", "--skill", "tdd", "--rename", "two-tdd", "--agent", "claude-code", "universal", "--yes"], project, fixtures)


class ReferencesAfterARename(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        fixtures = pathlib.Path(folder.name) / "fixtures"
        cls.project = pathlib.Path(folder.name) / "project"
        (cls.project / "home").mkdir(parents=True)
        libraries_that_each_publish_tdd(fixtures)
        rename_with_the_cli(cls.project, fixtures)
        cls.references = cross_library_references.install_references(cls.project)

    def landing(self, library, form):
        """Whether each reference in this form from the library's guide reaches a skill of its own library."""
        return [reference.target_source == reference.source for reference in self.references if reference.file.startswith(f"{library}-guide/") and reference.form == form]

    def held(self, library, form):
        return [reference for reference in cross_library_references.held(self.references, []) if reference.file.startswith(f"{library}-guide/") and reference.form == form]

    def assert_reaches_the_other_library(self, form):
        self.assertEqual(
            self.landing("two", form),
            [False],
            fixed_at_the_source(f"test_the_check_holds_a_renamed_library_s_{form}_to_the_other_library", "the renamed library's verdicts in cross-library-references.json"),
        )

    def test_the_cli_s_rename_leaves_a_link_reaching_the_other_library_s_skill(self):
        self.assert_reaches_the_other_library("link")

    def test_the_cli_s_rename_leaves_a_slash_name_reaching_the_other_library_s_skill(self):
        self.assert_reaches_the_other_library("slash")

    def test_the_cli_s_rename_leaves_a_bold_skill_name_reaching_the_other_library_s_skill(self):
        self.assert_reaches_the_other_library("bold")

    def test_the_cli_leaves_a_library_that_keeps_its_names_reaching_its_own_skills(self):
        self.assertEqual(self.landing("one", "link") + self.landing("one", "slash") + self.landing("one", "bold"), [True, True, True])

    def test_the_check_holds_a_renamed_library_s_link_to_the_other_library(self):
        self.assertEqual(len(self.held("two", "link")), 1)

    def test_the_check_holds_a_renamed_library_s_slash_to_the_other_library(self):
        self.assertEqual(len(self.held("two", "slash")), 1)

    def test_the_check_holds_a_renamed_library_s_bold_to_the_other_library(self):
        self.assertEqual(len(self.held("two", "bold")), 1)

    def test_the_check_passes_a_library_that_keeps_its_names(self):
        self.assertEqual(self.held("one", "link") + self.held("one", "slash") + self.held("one", "bold"), [])


if __name__ == "__main__":
    unittest.main()
