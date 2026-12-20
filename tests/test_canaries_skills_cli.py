"""Canaries for the skills CLI problems scripts/install-skills.sh works around, run against the CLI package-lock.json locks.

Each library is a local fixture: the CLI adds it from a folder, and the install script reaches it through stubs for npx and curl."""
import json
import os
import pathlib
import posixpath
import re
import shutil
import subprocess
import tempfile
import unittest

from fixed_at_the_source import fixed_at_the_source

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILLS_CLI = ROOT / "node_modules" / ".bin" / "skills"
COMMIT = "0123456789abcdef0123456789abcdef01234567"
NPX_STUB = """#!/usr/bin/env bash
shift 2
arguments=()
for argument in "$@"; do
  if [[ "$argument" =~ ^([^/#]+/[^/#]+)/?([^#]*)#[0-9a-f]{40}$ ]]; then
    argument="$FIXTURES/${BASH_REMATCH[1]}/${BASH_REMATCH[2]}"
  fi
  arguments+=("$argument")
done
exec "$SKILLS_CLI" "${arguments[@]}"
"""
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


def add_with_the_cli(project, fixtures, folder):
    """The CLI's own add, from a local folder, with no workaround."""
    run([SKILLS_CLI, "add", fixtures / folder, "--skill", "*", "--agent", "claude-code", "universal", "--yes"], project, fixtures)


def install_through_the_glue(project, fixtures, library):
    """scripts/install-skills.sh, copied into the project with the pstack glue it calls, reaching the fixtures through npx and curl stubs."""
    (project / "scripts").mkdir(exist_ok=True)
    for script in ("install-skills.sh", "copy-pstack-glue.sh"):
        shutil.copy(ROOT / "scripts" / script, project / "scripts")
    stubs = project / "stubs"
    stubs.mkdir()
    for name, body in {"npx": NPX_STUB, "curl": CURL_STUB, "npm": "#!/usr/bin/env bash\n"}.items():
        (stubs / name).write_text(body)
        (stubs / name).chmod(0o755)
    run(["bash", project / "scripts" / "install-skills.sh", library, COMMIT], project, fixtures, path=stubs)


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
        self.project.mkdir()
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
            fixed_at_the_source("test_the_glue_installs_both_sources_skills_of_the_same_name", "the renames and the name-collision guard in scripts/install-skills.sh"),
        )

    def test_the_glue_installs_both_sources_skills_of_the_same_name(self):
        install_through_the_glue(self.project, self.fixtures, "cursor/plugins")

        self.assertEqual({MATT_POCOCK_TDD, PSTACK_TDD} - installed_descriptions(self.project), set())


    def test_the_cli_s_lock_holds_one_entry_for_a_name_two_sources_ship(self):
        add_with_the_cli(self.project, self.fixtures, "cursor/plugins/pstack")

        self.assertEqual(
            len(lock_entries_for(self.project, "tdd")),
            1,
            fixed_at_the_source("test_the_glue_s_lock_holds_an_entry_for_each_source_of_a_name", "the renames and the name-collision guard in scripts/install-skills.sh"),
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
            fixed_at_the_source("test_the_glue_installs_only_the_skills_plugin_json_publishes", "the plugin.json read in scripts/install-skills.sh"),
        )

    def test_the_glue_installs_only_the_skills_plugin_json_publishes(self):
        install_through_the_glue(self.project, self.fixtures, "mattpocock/skills")

        self.assertEqual(set(installed_skills(self.project)), {"tdd"})


if __name__ == "__main__":
    unittest.main()
