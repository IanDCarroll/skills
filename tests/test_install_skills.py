import contextlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import install_skills  # noqa: E402
from install_skills import LibraryAtCommit, Refused  # noqa: E402

PSTACK_GLUE_SCRIPT = ROOT / "scripts" / "copy-pstack-glue.sh"
SCANNER_SCRIPT = ROOT / "scripts" / "install-scanner.sh"
SCANNER_PATH_SCRIPT = ROOT / "scripts" / "scanner-path.sh"
SCANNER_PATH_HOOK = ROOT / "hooks" / "put-scanner-on-path.sh"
SKILL_VETTING = ROOT / "skills" / "engineering" / "skill-vetting"
COMMIT = "0123456789abcdef0123456789abcdef01234567"
MATT_POCOCK = "mattpocock/skills"
SKILLSPECTOR = "NVIDIA/SkillSpector"
PSTACK = "cursor/plugins"
THIS_LIBRARY = "IanDCarroll/skills"
STUB = """#!/usr/bin/env bash
echo "{name} $*"
"""
PLUGIN = '{"name": "mattpocock-skills", "skills": ["./skills/engineering/tdd", "./skills/productivity/grill-me"]}'
CURL_STUB = """#!/usr/bin/env bash
echo "curl $*" >&2
output= url=
while [ $# -gt 0 ]; do
  case "$1" in
    -o) output="$2"; shift 2 ;;
    -*) shift ;;
    *) url="$1"; shift ;;
  esac
done
within="${url#https://raw.githubusercontent.com/cursor/plugins/}"
mkdir -p "$(dirname "$output")"
printf '%s at %s' "${within#*/pstack/}" "${within%%/*}" > "$output"
"""


def run_with_stubs(script, names, *arguments, stubbed=None, cwd=None):
    with tempfile.TemporaryDirectory() as stubs:
        bodies = {name: STUB.format(name=name) for name in names} | (stubbed or {})
        for name, body in bodies.items():
            stub = pathlib.Path(stubs) / name
            stub.write_text(body)
            stub.chmod(0o755)
        return subprocess.run(
            ["bash", str(script), *arguments],
            cwd=cwd or stubs,
            env={**os.environ, "PATH": f"{stubs}:{os.environ['PATH']}"},
            capture_output=True,
            text=True,
        )


def install_scanner():
    return run_with_stubs(SCANNER_SCRIPT, ("uv",))


def listing(*names):
    """The skills CLI's --list output, each name in color as on a terminal."""
    return "\u2502\n\u25c7  Available Skills\n" + "".join(f"\u2502\n\u2502    \x1b[36m{name}\x1b[39m\n\u2502\n\u2502      A skill.\n" for name in names) + "\u2514  Use --skill <name>\n"


class CheckedCommit(unittest.TestCase):
    def test_a_full_commit_passes(self):
        self.assertEqual(install_skills.checked_commit(COMMIT), COMMIT)

    def test_a_tag_is_refused_naming_the_full_commit_it_needs(self):
        with self.assertRaisesRegex(Refused, "full commit"):
            install_skills.checked_commit("v1.3.2")


class Library(unittest.TestCase):
    def test_pstack_renames_the_names_another_library_installs(self):
        self.assertEqual(install_skills.library(PSTACK).renames, {"tdd": "pstack-tdd", "teach": "pstack-teach"})

    def test_a_library_with_no_ready_folders_listed_is_refused_naming_the_libraries_it_installs(self):
        with self.assertRaisesRegex(Refused, SKILLSPECTOR):
            install_skills.library("example/skills")


class ListedNames(unittest.TestCase):
    def test_the_names_are_read_from_a_listing_in_color(self):
        self.assertEqual(install_skills.listed_names(listing("skill-inspector", "grill-me")), ["skill-inspector", "grill-me"])

    def test_a_listing_with_no_skills_is_refused(self):
        with self.assertRaisesRegex(Refused, "listed no skills"):
            install_skills.listed_names(listing())


class Clashes(unittest.TestCase):
    def test_a_name_another_source_installs_is_a_clash_naming_the_skill(self):
        clashes = install_skills.clashes(SKILLSPECTOR, ["grill-me"], {}, {"grill-me": {"source": MATT_POCOCK}})

        self.assertIn("'grill-me'", clashes[0])

    def test_a_name_another_source_installs_is_a_clash_naming_that_source(self):
        clashes = install_skills.clashes(SKILLSPECTOR, ["grill-me"], {}, {"grill-me": {"source": MATT_POCOCK}})

        self.assertIn(MATT_POCOCK, clashes[0])

    def test_a_new_name_another_source_installs_is_a_clash_naming_the_new_name(self):
        clashes = install_skills.clashes(PSTACK, ["tdd"], {"tdd": "pstack-tdd"}, {"pstack-tdd": {"source": SKILLSPECTOR}})

        self.assertIn("'pstack-tdd'", clashes[0])

    def test_a_name_the_same_source_installed_before_is_no_clash(self):
        self.assertEqual(install_skills.clashes(SKILLSPECTOR, ["skill-inspector"], {}, {"skill-inspector": {"source": SKILLSPECTOR}}), [])

    def test_a_declared_rename_is_no_clash(self):
        self.assertEqual(install_skills.clashes(PSTACK, ["tdd"], {"tdd": "pstack-tdd"}, {"tdd": {"source": MATT_POCOCK}}), [])


class AddArguments(unittest.TestCase):
    def test_each_folder_adds_its_skills_at_the_commit_for_the_two_agents(self):
        arguments = install_skills.add_arguments(MATT_POCOCK, ["skills/engineering/tdd"], COMMIT, {})

        self.assertEqual(arguments, [["add", f"mattpocock/skills/skills/engineering/tdd#{COMMIT}", "--skill", "*", "--agent", "claude-code", "universal", "--yes"]])

    def test_a_library_with_renames_adds_every_skill_but_the_renamed_ones(self):
        arguments = install_skills.add_arguments(PSTACK, ["pstack"], COMMIT, {"tdd": "pstack-tdd", "teach": "pstack-teach"})

        self.assertEqual(arguments[0], ["add", f"cursor/plugins/pstack#{COMMIT}", "--skill", "*", "--exclude", "tdd", "teach", "--agent", "claude-code", "universal", "--yes"])

    def test_a_library_with_renames_adds_each_renamed_skill_under_its_new_name(self):
        arguments = install_skills.add_arguments(PSTACK, ["pstack"], COMMIT, {"tdd": "pstack-tdd"})

        self.assertEqual(arguments[1], ["add", f"cursor/plugins/pstack#{COMMIT}", "--skill", "tdd", "--rename", "pstack-tdd", "--agent", "claude-code", "universal", "--yes"])


class FakeShell:
    """Records each command and where it ran, answers fetches from a table, and answers the skills CLI's listing."""

    def __init__(self, fetched=None, listed=("skill-inspector",)):
        self.fetched = {f"https://raw.githubusercontent.com/{MATT_POCOCK}/{COMMIT}/.claude-plugin/plugin.json": PLUGIN} if fetched is None else fetched
        self.listed = listed
        self.ran = []
        self.urls = []
        self.said = io.StringIO()

    def fetch(self, url):
        self.urls.append(url)
        return self.fetched.get(url)

    def run(self, command, cwd):
        self.ran.append((command, cwd))

    def read(self, command, cwd):
        """Answers the skills CLI's listing, and runs any other command, such as git's, for real."""
        if command[:len(install_skills.skills())] != install_skills.skills():
            return install_skills.Shell().read(command, cwd)
        self.ran.append((command, cwd))
        return listing(*self.listed)

    def say(self, line):
        print(line, file=self.said)


def skills_arguments(shell):
    """The arguments of each skills CLI call, after the command that runs the locked CLI."""
    prefix = install_skills.skills()
    return [command[len(prefix):] for command, _ in shell.ran if command[:len(prefix)] == prefix]


class Project:
    """A git checkout; with a git folder, its .git is a file naming that folder, as in a worktree or submodule."""

    def __init__(self, folder, lock=None, git_folder=None):
        self.root = pathlib.Path(folder)
        separate = ["--separate-git-dir", str(git_folder)] if git_folder else []
        subprocess.run(["git", "init", "-q", *separate, str(self.root)], check=True)
        if lock is not None:
            (self.root / "skills-lock.json").write_text(json.dumps({"skills": lock}))

    def install(self, shell, addition=None):
        install_skills.install(addition, self.root, shell)
        return shell


def locked(source):
    return {"commit": COMMIT, "source": source, "sourceType": "github"}


def install(addition=None, lock=None, **shell):
    with tempfile.TemporaryDirectory() as folder:
        return Project(folder, lock).install(FakeShell(**shell), addition)


def refusal(addition, lock=None, **shell):
    fake = FakeShell(**shell)
    with tempfile.TemporaryDirectory() as folder:
        try:
            Project(folder, lock).install(fake, addition)
        except Refused as refused:
            return str(refused), fake
    return "", fake


MATT_POCOCK_COMMIT = "1111111111111111111111111111111111111111"
SKILLSPECTOR_COMMIT = "2222222222222222222222222222222222222222"
PSTACK_COMMIT = "3333333333333333333333333333333333333333"
OLDER_COMMIT = "4444444444444444444444444444444444444444"


def bundle(lock):
    """A FakeShell serving this repo's plugin.json and skills-lock.json at COMMIT, and Matt Pocock's plugin.json at its locked commit."""
    raw = "https://raw.githubusercontent.com"
    return FakeShell(fetched={
        f"{raw}/{THIS_LIBRARY}/{COMMIT}/.claude-plugin/plugin.json": '{"skills": ["./skills/engineering/git-workflow"]}',
        f"{raw}/{THIS_LIBRARY}/{COMMIT}/skills-lock.json": json.dumps({"skills": lock}),
        f"{raw}/{MATT_POCOCK}/{MATT_POCOCK_COMMIT}/.claude-plugin/plugin.json": PLUGIN,
    })


def locked_at(source, commit):
    return {"commit": commit, "source": source, "sourceType": "github"}


def added(shell):
    return [arguments[1] for arguments in skills_arguments(shell) if arguments[0] == "add" and "--list" not in arguments]


class Install(unittest.TestCase):
    def test_the_locked_skills_cli_installs_in_this_repo_before_anything_runs(self):
        shell = install(LibraryAtCommit(MATT_POCOCK, COMMIT))

        self.assertEqual(shell.ran[0], (["npm", "ci", "--ignore-scripts", "--no-fund"], install_skills.THIS_REPO))

    def test_plugin_json_is_fetched_at_that_commit(self):
        shell = install(LibraryAtCommit(MATT_POCOCK, COMMIT))

        self.assertEqual(shell.urls, [f"https://raw.githubusercontent.com/mattpocock/skills/{COMMIT}/.claude-plugin/plugin.json"])

    def test_a_commit_adds_each_skill_its_plugin_json_publishes(self):
        shell = install(LibraryAtCommit(MATT_POCOCK, COMMIT))

        self.assertEqual([arguments[1] for arguments in skills_arguments(shell)], [f"mattpocock/skills/skills/engineering/tdd#{COMMIT}", f"mattpocock/skills/skills/productivity/grill-me#{COMMIT}"])

    def test_the_skills_cli_installs_into_the_project(self):
        with tempfile.TemporaryDirectory() as folder:
            shell = Project(folder).install(FakeShell(), LibraryAtCommit(MATT_POCOCK, COMMIT))

        self.assertEqual(shell.ran[-1][1], pathlib.Path(folder))

    def test_a_missing_plugin_json_is_refused_naming_the_file(self):
        message, _ = refusal(LibraryAtCommit(MATT_POCOCK, COMMIT), fetched={})

        self.assertIn(".claude-plugin/plugin.json", message)

    def test_a_missing_plugin_json_is_refused_naming_the_commit(self):
        message, _ = refusal(LibraryAtCommit(MATT_POCOCK, COMMIT), fetched={})

        self.assertIn(COMMIT, message)

    def test_a_refused_plugin_json_runs_nothing(self):
        _, shell = refusal(LibraryAtCommit(MATT_POCOCK, COMMIT), fetched={f"https://raw.githubusercontent.com/{MATT_POCOCK}/{COMMIT}/.claude-plugin/plugin.json": '{"skills": ["../x"]}'})

        self.assertEqual(shell.ran, [])

    def test_a_refused_commit_runs_nothing(self):
        _, shell = refusal(LibraryAtCommit(MATT_POCOCK, "v1.3.2"))

        self.assertEqual(shell.ran, [])

    def test_this_repo_adds_each_skill_its_plugin_json_publishes_at_that_commit(self):
        with tempfile.TemporaryDirectory() as folder:
            shell = Project(folder).install(bundle({}), LibraryAtCommit(THIS_LIBRARY, COMMIT))

        self.assertEqual(added(shell), [f"IanDCarroll/skills/skills/engineering/git-workflow#{COMMIT}"])

    def test_skillspector_lists_its_skills_folder_at_that_commit(self):
        shell = install(LibraryAtCommit(SKILLSPECTOR, COMMIT))

        self.assertEqual(skills_arguments(shell)[0], ["add", f"NVIDIA/SkillSpector/skills#{COMMIT}", "--list"])

    def test_skillspector_adds_its_skills_folder_at_that_commit(self):
        shell = install(LibraryAtCommit(SKILLSPECTOR, COMMIT))

        self.assertEqual(skills_arguments(shell)[1][:2], ["add", f"NVIDIA/SkillSpector/skills#{COMMIT}"])

    def test_a_skill_the_library_no_longer_publishes_is_removed_after_the_add(self):
        shell = install(LibraryAtCommit(MATT_POCOCK, COMMIT), lock={"old-skill": locked(MATT_POCOCK)})

        self.assertEqual(skills_arguments(shell)[-1], ["remove", "old-skill", "--yes"])

    def test_a_skill_another_library_installs_is_kept(self):
        shell = install(LibraryAtCommit(MATT_POCOCK, COMMIT), lock={"skill-inspector": locked(SKILLSPECTOR)})

        self.assertNotIn("remove", [arguments[0] for arguments in skills_arguments(shell)])

    def test_a_renamed_skill_the_library_still_publishes_is_kept(self):
        shell = install(LibraryAtCommit(PSTACK, COMMIT), lock={"pstack-tdd": locked(PSTACK)}, listed=("tdd", "poteto-mode"))

        self.assertNotIn("remove", [arguments[0] for arguments in skills_arguments(shell)])

    def test_a_clash_with_the_project_s_lock_is_refused(self):
        message, _ = refusal(LibraryAtCommit(SKILLSPECTOR, COMMIT), lock={"grill-me": locked(MATT_POCOCK)}, listed=("skill-inspector", "grill-me"))

        self.assertIn("grill-me", message)

    def test_a_folder_plugin_json_publishes_is_refused_when_another_source_installs_its_name(self):
        message, _ = refusal(LibraryAtCommit(MATT_POCOCK, COMMIT), lock={"grill-me": locked(SKILLSPECTOR)})

        self.assertIn("grill-me", message)

    def test_a_refused_clash_adds_nothing(self):
        _, shell = refusal(LibraryAtCommit(SKILLSPECTOR, COMMIT), lock={"grill-me": locked(MATT_POCOCK)}, listed=("grill-me",))

        self.assertNotIn("--yes", [argument for arguments in skills_arguments(shell) for argument in arguments])

    def test_pstack_copies_its_glue_at_that_commit_into_the_project(self):
        with tempfile.TemporaryDirectory() as folder:
            shell = Project(folder, {"tdd": locked(MATT_POCOCK), "teach": locked(MATT_POCOCK)}).install(FakeShell(listed=("tdd", "teach", "why")), LibraryAtCommit(PSTACK, COMMIT))

        self.assertEqual(shell.ran[-1], (["bash", str(PSTACK_GLUE_SCRIPT), COMMIT], pathlib.Path(folder)))

    def test_a_finished_install_says_the_command_that_runs_the_reference_check_by_its_absolute_path(self):
        shell = install(LibraryAtCommit(MATT_POCOCK, COMMIT))

        self.assertIn(f"python3 {ROOT / 'scripts' / 'cross_library_references.py'}", shell.said.getvalue())


EXCLUDED = ["/.agents/skills/", "/.claude/skills/", "/skills-lock.json", "/.claude/settings.local.json", "/.claude/agents/comment-sicko.md", "/.claude/agents/poteto-agent.md", "/.agents/pstack/"]


def excluded_after(addition=None, excluded="", lock=None):
    """The project's .git/info/exclude lines after an install."""
    with tempfile.TemporaryDirectory() as folder:
        project = Project(folder, lock)
        (project.root / ".git" / "info" / "exclude").write_text(excluded)
        project.install(FakeShell(), addition)
        return (project.root / ".git" / "info" / "exclude").read_text().splitlines()


class Exclude(unittest.TestCase):
    def test_an_install_into_another_project_keeps_what_it_installs_out_of_git(self):
        self.assertEqual(excluded_after(LibraryAtCommit(MATT_POCOCK, COMMIT)), EXCLUDED)

    def test_an_install_appends_only_the_lines_the_exclude_lacks(self):
        excluded = excluded_after(LibraryAtCommit(MATT_POCOCK, COMMIT), excluded="# the project's own\n/.claude/skills/\n")

        self.assertEqual(excluded, ["# the project's own", "/.claude/skills/", *[line for line in EXCLUDED if line != "/.claude/skills/"]])

    def test_a_restore_into_another_project_keeps_what_it_installs_out_of_git(self):
        self.assertEqual(excluded_after(lock={"tdd": locked(MATT_POCOCK)}), EXCLUDED)

    def test_an_install_where_git_is_a_file_keeps_what_it_installs_out_of_git_in_the_folder_it_names(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as git_folder:
            Project(folder, git_folder=pathlib.Path(git_folder) / "checkout").install(FakeShell(), LibraryAtCommit(MATT_POCOCK, COMMIT))

            self.assertEqual((pathlib.Path(git_folder) / "checkout" / "info" / "exclude").read_text().splitlines()[-len(EXCLUDED):], EXCLUDED)

    def test_an_install_into_a_checkout_without_an_info_folder_makes_one_for_the_exclude(self):
        with tempfile.TemporaryDirectory() as folder:
            project = Project(folder)
            shutil.rmtree(project.root / ".git" / "info")

            project.install(FakeShell(), LibraryAtCommit(MATT_POCOCK, COMMIT))

            self.assertEqual((project.root / ".git" / "info" / "exclude").read_text().splitlines(), EXCLUDED)

    def test_an_install_into_this_repo_leaves_its_exclude_alone(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(install_skills, "THIS_REPO", pathlib.Path(folder)):
            project = Project(folder)
            (project.root / ".git" / "info" / "exclude").write_text("# this repo's own\n")

            project.install(FakeShell(), LibraryAtCommit(MATT_POCOCK, COMMIT))

            self.assertEqual((project.root / ".git" / "info" / "exclude").read_text(), "# this repo's own\n")


SESSION_START = {"matcher": "startup|resume", "hooks": [
    {"type": "command", "command": f"python3 {ROOT / 'hooks' / 'check-installed-skills.py'}"},
    {"type": "command", "command": f"bash {ROOT / 'hooks' / 'put-scanner-on-path.sh'}"},
]}
OWN_SESSION_START = {"matcher": "startup", "hooks": [{"type": "command", "command": "echo hello"}]}


def local_settings_after(settings=None, installs=1):
    """The project's .claude/settings.local.json after each install."""
    with tempfile.TemporaryDirectory() as folder:
        project = Project(folder)
        path = project.root / ".claude" / "settings.local.json"
        if settings is not None:
            path.parent.mkdir()
            path.write_text(json.dumps(settings))
        for _ in range(installs):
            project.install(FakeShell(), LibraryAtCommit(MATT_POCOCK, COMMIT))
        return json.loads(path.read_text())


class SessionStart(unittest.TestCase):
    def test_an_install_into_another_project_declares_the_session_start_hooks_in_its_local_settings(self):
        self.assertEqual(local_settings_after()["hooks"]["SessionStart"], [SESSION_START])

    def test_an_install_keeps_the_local_settings_already_there(self):
        settings = local_settings_after({"permissions": {"allow": ["Bash(ls)"]}})

        self.assertEqual(settings["permissions"], {"allow": ["Bash(ls)"]})

    def test_an_install_adds_its_hooks_after_the_session_start_hooks_already_there(self):
        settings = local_settings_after({"hooks": {"SessionStart": [OWN_SESSION_START]}})

        self.assertEqual(settings["hooks"]["SessionStart"], [OWN_SESSION_START, SESSION_START])

    def test_a_second_install_declares_the_hooks_once(self):
        self.assertEqual(local_settings_after(installs=2)["hooks"]["SessionStart"], [SESSION_START])

    def test_an_install_into_this_repo_writes_no_local_settings(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(install_skills, "THIS_REPO", pathlib.Path(folder)):
            Project(folder).install(FakeShell(), LibraryAtCommit(MATT_POCOCK, COMMIT))

            self.assertFalse((pathlib.Path(folder) / ".claude" / "settings.local.json").exists())


class Bundle(unittest.TestCase):
    def test_this_repo_adds_each_other_library_its_lock_records_at_that_library_s_locked_commit(self):
        lock = {"tdd": locked_at(MATT_POCOCK, MATT_POCOCK_COMMIT), "skill-inspector": locked_at(SKILLSPECTOR, SKILLSPECTOR_COMMIT)}
        with tempfile.TemporaryDirectory() as folder:
            shell = Project(folder).install(bundle(lock), LibraryAtCommit(THIS_LIBRARY, COMMIT))

        self.assertEqual(added(shell), [
            f"NVIDIA/SkillSpector/skills#{SKILLSPECTOR_COMMIT}",
            f"mattpocock/skills/skills/engineering/tdd#{MATT_POCOCK_COMMIT}",
            f"mattpocock/skills/skills/productivity/grill-me#{MATT_POCOCK_COMMIT}",
            f"IanDCarroll/skills/skills/engineering/git-workflow#{COMMIT}",
        ])

    def test_this_repo_copies_pstack_s_glue_at_the_commit_its_lock_records(self):
        with tempfile.TemporaryDirectory() as folder:
            shell = Project(folder).install(bundle({"why": locked_at(PSTACK, PSTACK_COMMIT)}), LibraryAtCommit(THIS_LIBRARY, COMMIT))

        self.assertIn((["bash", str(PSTACK_GLUE_SCRIPT), PSTACK_COMMIT], pathlib.Path(folder)), shell.ran)

    def test_this_repo_skips_its_own_lock_entries(self):
        with tempfile.TemporaryDirectory() as folder:
            shell = Project(folder).install(bundle({"git-workflow": locked_at(THIS_LIBRARY, OLDER_COMMIT)}), LibraryAtCommit(THIS_LIBRARY, COMMIT))

        self.assertEqual(added(shell), [f"IanDCarroll/skills/skills/engineering/git-workflow#{COMMIT}"])

    def test_a_refused_bundle_adds_nothing(self):
        shell = bundle({"tdd": locked_at(MATT_POCOCK, MATT_POCOCK_COMMIT)})
        with tempfile.TemporaryDirectory() as folder, self.assertRaises(Refused):
            Project(folder, {"git-workflow": locked(SKILLSPECTOR)}).install(shell, LibraryAtCommit(THIS_LIBRARY, COMMIT))

        self.assertEqual(added(shell), [])

    def test_a_name_two_bundled_libraries_publish_is_refused(self):
        shell = bundle({"tdd": locked_at(MATT_POCOCK, MATT_POCOCK_COMMIT), "grill-me": locked_at(SKILLSPECTOR, SKILLSPECTOR_COMMIT)})
        shell.listed = ("grill-me",)
        with tempfile.TemporaryDirectory() as folder, self.assertRaises(Refused) as refused:
            Project(folder).install(shell, LibraryAtCommit(THIS_LIBRARY, COMMIT))

        self.assertIn("grill-me", str(refused.exception))


class Restore(unittest.TestCase):
    def test_no_library_restores_the_lock_without_changing_it(self):
        shell = install(lock={"why": locked(PSTACK)})

        self.assertEqual(skills_arguments(shell)[0][:2], ["install", "--frozen-lockfile"])

    def test_the_restore_installs_for_the_two_agents(self):
        shell = install(lock={"why": locked(PSTACK)})

        self.assertEqual(skills_arguments(shell)[0][2:], ["--agent", "claude-code", "universal"])

    def test_the_restore_copies_pstack_s_missing_glue_at_the_commit_the_lock_records(self):
        shell = install(lock={"why": locked(PSTACK)})

        self.assertEqual(shell.ran[-1][0], ["bash", str(PSTACK_GLUE_SCRIPT), "--missing", COMMIT])

    def test_a_restore_without_pstack_in_the_lock_copies_no_glue(self):
        shell = install(lock={"tdd": locked(MATT_POCOCK)})

        self.assertNotIn("bash", [command[0] for command, _ in shell.ran])


class Main(unittest.TestCase):
    def test_a_refusal_exits_1(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(install_skills.main(["example/skills", COMMIT]), 1)

    def test_a_refusal_says_why(self):
        said = io.StringIO()

        with contextlib.redirect_stderr(said):
            install_skills.main(["example/skills", COMMIT])

        self.assertIn("install-skills: ", said.getvalue())


class ChildEnvironment(unittest.TestCase):
    def test_a_child_never_sees_a_token_in_the_caller_s_environment(self):
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "planted-token"}):
            seen = install_skills.Shell().read(["env"], ROOT)

        self.assertFalse("planted-token" in seen)


class PstackGlueRepo:
    def __init__(self, folder):
        self.root = pathlib.Path(folder).resolve()

    def copy(self, *arguments):
        return run_with_stubs(PSTACK_GLUE_SCRIPT, (), *arguments, stubbed={"curl": CURL_STUB}, cwd=self.root)

    def write(self, path, text):
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_text(text)

    def read(self, path):
        return (self.root / path).read_text()


class PstackGlue(unittest.TestCase):
    def copied(self, path, *arguments):
        with tempfile.TemporaryDirectory() as folder:
            repo = PstackGlueRepo(folder)
            repo.copy(*arguments)
            return repo.read(path)

    def fetched(self):
        with tempfile.TemporaryDirectory() as folder:
            return PstackGlueRepo(folder).copy(COMMIT).stderr

    def test_pstack_files_are_fetched_by_exact_path_at_that_commit(self):
        self.assertIn(f"https://raw.githubusercontent.com/cursor/plugins/{COMMIT}/pstack/docs/harness/claude-code.md", self.fetched())

    def test_pstack_is_not_fetched_as_a_tarball(self):
        self.assertNotIn("codeload", self.fetched())

    def test_pstack_other_harness_guides_are_not_fetched(self):
        self.assertNotIn("docs/harness/cursor.md", self.fetched())

    def test_pstack_comment_sicko_agent_is_copied_into_the_claude_code_agents_folder(self):
        self.assertEqual(self.copied(".claude/agents/comment-sicko.md", COMMIT), f"agents/comment-sicko.md at {COMMIT}")

    def test_pstack_agents_are_copied_into_the_claude_code_agents_folder(self):
        self.assertEqual(self.copied(".claude/agents/poteto-agent.md", COMMIT), f"agents/poteto-agent.md at {COMMIT}")

    def test_pstack_readme_is_copied_into_the_pstack_folder(self):
        self.assertEqual(self.copied(".agents/pstack/README.md", COMMIT), f"README.md at {COMMIT}")

    def test_pstack_guide_is_copied_into_the_pstack_folder(self):
        self.assertEqual(self.copied(".agents/pstack/docs/guide/01-setup.md", COMMIT), f"docs/guide/01-setup.md at {COMMIT}")

    def test_pstack_claude_code_harness_guide_is_copied_into_the_pstack_folder(self):
        self.assertEqual(self.copied(".agents/pstack/docs/harness/claude-code.md", COMMIT), f"docs/harness/claude-code.md at {COMMIT}")

    def test_pstack_skills_stay_out_of_the_pstack_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = PstackGlueRepo(folder)

            repo.copy(COMMIT)

            self.assertFalse((repo.root / ".agents" / "pstack" / "skills").exists())

    def test_a_copy_overwrites_a_pstack_doc_already_there(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = PstackGlueRepo(folder)
            repo.write(".agents/pstack/README.md", "older")

            repo.copy(COMMIT)

            self.assertEqual(repo.read(".agents/pstack/README.md"), f"README.md at {COMMIT}")

    def test_a_copy_deletes_nothing_in_the_pstack_folder_by_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = PstackGlueRepo(folder)
            repo.write(".agents/pstack/notes.md", "kept")

            repo.copy(COMMIT)

            self.assertEqual(repo.read(".agents/pstack/notes.md"), "kept")

    def test_copying_the_missing_files_keeps_a_pstack_file_that_is_already_there(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = PstackGlueRepo(folder)
            repo.write(".claude/agents/poteto-agent.md", "already there")

            repo.copy("--missing", COMMIT)

            self.assertEqual(repo.read(".claude/agents/poteto-agent.md"), "already there")

    def test_copying_the_missing_files_copies_a_missing_doc_beside_ones_already_there(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = PstackGlueRepo(folder)
            repo.write(".agents/pstack/README.md", "already there")

            repo.copy("--missing", COMMIT)

            self.assertEqual(repo.read(".agents/pstack/docs/harness/claude-code.md"), f"docs/harness/claude-code.md at {COMMIT}")


class InstallScanner(unittest.TestCase):
    def test_the_scanner_environment_is_made_fresh_with_a_python_uv_manages(self):
        result = install_scanner()

        self.assertEqual(result.stdout.splitlines()[0], f"uv venv --clear --managed-python --python 3.13 {SKILL_VETTING}/.venv")

    def test_the_scanner_environment_holds_exactly_the_locked_requirements(self):
        result = install_scanner()

        self.assertIn(f"uv pip sync --strict --python {SKILL_VETTING}/.venv/bin/python {SKILL_VETTING}/requirements.txt", result.stdout)


class ScannerRepo:
    def __init__(self, folder, with_environment):
        self.root = pathlib.Path(folder).resolve()
        (self.root / "scripts").mkdir(parents=True)
        shutil.copy(SCANNER_PATH_SCRIPT, self.root / "scripts")
        (self.root / "hooks").mkdir()
        shutil.copy(SCANNER_PATH_HOOK, self.root / "hooks")
        self.env_file = self.root / "env-file"
        self.bin = self.root / "skills" / "engineering" / "skill-vetting" / ".venv" / "bin"
        if with_environment:
            self.bin.mkdir(parents=True)

    def scanner_path(self):
        return subprocess.run(["bash", str(self.root / "scripts" / "scanner-path.sh")], cwd=self.root, capture_output=True, text=True)

    def session_start(self, environment):
        return subprocess.run(
            ["bash", str(self.root / "hooks" / "put-scanner-on-path.sh")],
            cwd=self.root,
            env={**{name: value for name, value in os.environ.items() if name != "CLAUDE_ENV_FILE"}, **environment},
            input="{}",
            capture_output=True,
            text=True,
        )


class ScannerPath(unittest.TestCase):
    def test_a_built_scanner_environment_prints_its_bin_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = ScannerRepo(folder, with_environment=True)

            result = repo.scanner_path()

        self.assertEqual(result.stdout, f"{repo.bin}\n")

    def test_no_scanner_environment_exits_non_zero(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = ScannerRepo(folder, with_environment=False)

            result = repo.scanner_path()

        self.assertNotEqual(result.returncode, 0)

    def test_no_scanner_environment_prints_no_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = ScannerRepo(folder, with_environment=False)

            result = repo.scanner_path()

        self.assertEqual(result.stdout, "")


class ScannerPathHook(unittest.TestCase):
    def test_session_start_appends_the_scanner_path_line_to_the_claude_env_file(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = ScannerRepo(folder, with_environment=True)
            repo.env_file.write_text("export ANOTHER_HOOK=1\n")

            repo.session_start({"CLAUDE_ENV_FILE": str(repo.env_file)})

            self.assertEqual(repo.env_file.read_text(), f'export ANOTHER_HOOK=1\nexport PATH={repo.bin}:"$PATH"\n')

    def test_session_start_s_line_puts_a_clone_folder_with_shell_characters_first_on_the_path_as_written(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = ScannerRepo(pathlib.Path(folder) / 'clone "$(touch ran)" `x`', with_environment=True)
            repo.session_start({"CLAUDE_ENV_FILE": str(repo.env_file)})

            path = subprocess.run(["bash", "-c", '. "$1"; printf %s "$PATH"', "bash", str(repo.env_file)], cwd=folder, capture_output=True, text=True).stdout

            self.assertEqual(path.split(":")[0], str(repo.bin))


    def test_session_start_without_a_claude_env_file_exits_0(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = ScannerRepo(folder, with_environment=True)

            result = repo.session_start({})

        self.assertEqual(result.returncode, 0)

    def test_session_start_without_a_claude_env_file_says_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = ScannerRepo(folder, with_environment=True)

            result = repo.session_start({})

        self.assertEqual(result.stdout + result.stderr, "")


    def test_session_start_exits_0_when_the_claude_env_file_cannot_be_written(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = ScannerRepo(folder, with_environment=True)

            result = repo.session_start({"CLAUDE_ENV_FILE": str(repo.root / "missing-folder" / "env-file")})

        self.assertEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
