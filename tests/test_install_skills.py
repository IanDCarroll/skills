import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "install-skills.sh"
PSTACK_GLUE_SCRIPT = ROOT / "scripts" / "copy-pstack-glue.sh"
SCANNER_SCRIPT = ROOT / "scripts" / "install-scanner.sh"
SCANNER_PATH_SCRIPT = ROOT / "scripts" / "scanner-path.sh"
SCANNER_PATH_HOOK = ROOT / "hooks" / "put-scanner-on-path.sh"
SKILL_VETTING = ROOT / "skills" / "engineering" / "skill-vetting"
COMMIT = "0123456789abcdef0123456789abcdef01234567"
MATT_POCOCK = "mattpocock/skills"
SKILLSPECTOR = "NVIDIA/SkillSpector"
PSTACK = "cursor/plugins"
STUB = """#!/usr/bin/env bash
echo "{name} $*"
echo "{name} ran in $PWD"
echo "{name} DO_NOT_TRACK=${{DO_NOT_TRACK:-}}"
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
case "$url" in
  *plugin.json) printf '%s' '{plugin}' ;;
  https://raw.githubusercontent.com/cursor/plugins/*)
    within="${{url#https://raw.githubusercontent.com/cursor/plugins/}}"
    mkdir -p "$(dirname "$output")"
    printf '%s at %s' "${{within#*/pstack/}}" "${{within%%/*}}" > "$output"
    ;;
esac
"""
LIST_NPX_STUB = """#!/usr/bin/env bash
case " $* " in
  *" --list "*)
    echo "npx $*" >&2
    cyan=$'\\e[36m' plain=$'\\e[39m'
    [ -n "${{NO_COLOR:-}}" ] && cyan= plain=
    printf '│\\n◇  Available Skills\\n'
    for name in {listing}; do
      printf '│\\n│    %s%s%s\\n│\\n│      A skill that does one thing.\\n' "$cyan" "$name" "$plain"
    done
    printf '│\\n└  Use --skill <name> to install specific skills\\n'
    ;;
  *)
    echo "npx $*"
    echo "npx ran in $PWD"
    echo "npx DO_NOT_TRACK=${{DO_NOT_TRACK:-}}"
    ;;
esac
"""
MISSING_CURL_STUB = """#!/usr/bin/env bash
echo "curl: (22) The requested URL returned error: 404" >&2
exit 22
"""


def run_with_stubs(script, names, *arguments, stubbed=None):
    with tempfile.TemporaryDirectory() as stubs:
        bodies = {name: STUB.format(name=name) for name in names} | (stubbed or {})
        for name, body in bodies.items():
            stub = pathlib.Path(stubs) / name
            stub.write_text(body)
            stub.chmod(0o755)
        return subprocess.run(
            ["bash", str(script), *arguments],
            cwd=stubs,
            env={**os.environ, "PATH": f"{stubs}:{os.environ['PATH']}"},
            capture_output=True,
            text=True,
        )


def curl_stub(plugin=PLUGIN):
    return CURL_STUB.format(plugin=plugin)


def list_npx_stub(listing):
    return LIST_NPX_STUB.format(listing=" ".join(listing))


def install_skills(*arguments, plugin=PLUGIN):
    return install_skills_with_curl(curl_stub(plugin), *arguments)


def install_skills_with_curl(curl, *arguments):
    return run_with_stubs(SCRIPT, ("npm",), *arguments, stubbed={"curl": curl, "npx": list_npx_stub(("skill-inspector",))})


def install_scanner():
    return run_with_stubs(SCANNER_SCRIPT, ("uv",))


class InstallSkills(unittest.TestCase):
    def test_a_commit_adds_a_skill_its_plugin_json_publishes_at_that_commit_for_claude_code_and_universal(self):
        result = install_skills(MATT_POCOCK, COMMIT)

        self.assertIn(f"npx --no-install skills add mattpocock/skills/skills/productivity/grill-me#{COMMIT} --skill * --agent claude-code universal --yes", result.stdout)

    def test_a_commit_adds_only_the_skills_its_plugin_json_publishes(self):
        result = install_skills(MATT_POCOCK, COMMIT)

        self.assertEqual(result.stdout.count("skills add"), 2)

    def test_plugin_json_is_read_at_that_commit(self):
        result = install_skills(MATT_POCOCK, COMMIT)

        self.assertIn(f"https://raw.githubusercontent.com/mattpocock/skills/{COMMIT}/.claude-plugin/plugin.json", result.stderr)

    def test_a_plugin_json_that_publishes_no_skills_is_refused(self):
        result = install_skills(MATT_POCOCK, COMMIT, plugin='{"skills": []}')

        self.assertEqual(result.returncode, 1)

    def test_a_refused_plugin_json_says_it_publishes_no_skills(self):
        result = install_skills(MATT_POCOCK, COMMIT, plugin='{"skills": []}')

        self.assertIn("publishes no skills", result.stderr)

    def test_a_refused_plugin_json_installs_nothing(self):
        result = install_skills(MATT_POCOCK, COMMIT, plugin='{"skills": []}')

        self.assertEqual(result.stdout, "")

    def test_a_missing_plugin_json_is_refused(self):
        result = install_skills_with_curl(MISSING_CURL_STUB, MATT_POCOCK, COMMIT)

        self.assertEqual(result.returncode, 1)

    def test_a_missing_plugin_json_names_the_file_and_the_commit(self):
        result = install_skills_with_curl(MISSING_CURL_STUB, MATT_POCOCK, COMMIT)

        self.assertIn(f"no .claude-plugin/plugin.json at {COMMIT}", result.stderr)

    def test_skillspector_adds_its_skills_folder_at_that_commit_for_claude_code_and_universal(self):
        result = install_skills(SKILLSPECTOR, COMMIT)

        self.assertIn(f"npx --no-install skills add NVIDIA/SkillSpector/skills#{COMMIT} --skill * --agent claude-code universal --yes", result.stdout)

    def test_a_library_with_no_ready_folders_listed_is_refused(self):
        result = install_skills("example/skills", COMMIT)

        self.assertEqual(result.returncode, 1)

    def test_a_refused_library_names_the_libraries_it_installs(self):
        result = install_skills("example/skills", COMMIT)

        self.assertIn("NVIDIA/SkillSpector", result.stderr)

    def test_a_refused_library_installs_nothing(self):
        result = install_skills("example/skills", COMMIT)

        self.assertEqual(result.stdout, "")

    def test_the_skills_cli_runs_with_telemetry_off(self):
        result = install_skills(MATT_POCOCK, COMMIT)

        self.assertIn("npx DO_NOT_TRACK=1", result.stdout)

    def test_the_skills_cli_installs_into_this_repo(self):
        result = install_skills(MATT_POCOCK, COMMIT)

        self.assertIn(f"npx ran in {ROOT}", result.stdout)

    def test_the_locked_skills_cli_installs_before_it_runs(self):
        result = install_skills(MATT_POCOCK, COMMIT)

        self.assertEqual(result.stdout.splitlines()[0], "npm ci --ignore-scripts --no-fund")


    def test_a_tag_is_refused_since_it_can_move(self):
        result = install_skills(MATT_POCOCK, "v1.3.2")

        self.assertEqual(result.returncode, 1)

    def test_a_refused_commit_names_the_full_commit_it_needs(self):
        result = install_skills(MATT_POCOCK, "v1.3.2")

        self.assertIn("full commit", result.stderr)

    def test_a_refused_commit_installs_nothing(self):
        result = install_skills(MATT_POCOCK, "v1.3.2")

        self.assertEqual(result.stdout, "")


class InstallRepo:
    def __init__(self, folder, lock):
        self.root = pathlib.Path(folder).resolve()
        (self.root / "scripts").mkdir(parents=True)
        shutil.copy(SCRIPT, self.root / "scripts")
        shutil.copy(PSTACK_GLUE_SCRIPT, self.root / "scripts")
        (self.root / "skills-lock.json").write_text(json.dumps({"skills": lock}))

    def install(self, *arguments, listing=()):
        stubbed = {"curl": curl_stub(), "npx": list_npx_stub(listing)}
        return run_with_stubs(self.root / "scripts" / "install-skills.sh", ("npm",), *arguments, stubbed=stubbed)

    def read(self, path):
        return (self.root / path).read_text()


def locked(source):
    return {"commit": COMMIT, "source": source, "sourceType": "github"}


class Restore(unittest.TestCase):
    def restore(self):
        with tempfile.TemporaryDirectory() as folder:
            return InstallRepo(folder, {"why": locked(PSTACK)}).install()

    def test_no_commit_restores_claude_code_and_universal_from_the_lock_without_changing_it(self):
        result = self.restore()

        self.assertIn("npx --no-install skills install --frozen-lockfile --agent claude-code universal", result.stdout)

    def test_the_restore_runs_with_telemetry_off(self):
        result = self.restore()

        self.assertIn("npx DO_NOT_TRACK=1", result.stdout)


class CrossLibraryReferenceCheck(unittest.TestCase):
    def install(self, *arguments):
        with tempfile.TemporaryDirectory() as folder:
            repo = InstallRepo(folder, {"tdd": locked(MATT_POCOCK), "poteto-help": locked(PSTACK)})
            (repo.root / ".agents" / "skills" / "poteto-help").mkdir(parents=True)
            (repo.root / ".agents" / "skills" / "poteto-help" / "SKILL.md").write_text("Run `/tdd`.\n")
            return repo.install(*arguments, listing=("poteto-help",))

    def test_a_restore_leaves_an_unreviewed_reference_to_the_reference_check(self):
        result = self.install()

        self.assertEqual(result.returncode, 0)

    def test_an_add_leaves_an_unreviewed_reference_to_the_reference_check(self):
        result = self.install(PSTACK, COMMIT)

        self.assertEqual(result.returncode, 0)

    def test_a_finished_install_prints_the_command_that_runs_the_reference_check_by_its_absolute_path(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = InstallRepo(folder, {"why": locked(PSTACK)})

            result = repo.install()

        self.assertIn(f"python3 {repo.root / 'scripts' / 'cross_library_references.py'}", result.stdout)


class CollisionGuard(unittest.TestCase):
    def test_a_skill_another_source_installs_under_the_same_name_is_refused_without_a_declared_rename(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = InstallRepo(folder, {"grill-me": locked(MATT_POCOCK)})

            result = repo.install(SKILLSPECTOR, COMMIT, listing=("skill-inspector", "grill-me"))

        self.assertEqual(result.returncode, 1)

    def test_a_refused_clash_names_the_skill_and_the_source_that_installs_it(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = InstallRepo(folder, {"grill-me": locked(MATT_POCOCK)})

            result = repo.install(SKILLSPECTOR, COMMIT, listing=("skill-inspector", "grill-me"))

        self.assertIn(f"'grill-me', which {MATT_POCOCK}", result.stderr)

    def test_a_refused_clash_installs_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = InstallRepo(folder, {"grill-me": locked(MATT_POCOCK)})

            result = repo.install(SKILLSPECTOR, COMMIT, listing=("skill-inspector", "grill-me"))

        self.assertNotIn("--yes", result.stdout)

    def test_the_skill_list_is_the_one_the_skills_cli_resolves_at_that_commit(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = InstallRepo(folder, {})

            result = repo.install(SKILLSPECTOR, COMMIT, listing=("skill-inspector",))

        self.assertIn(f"npx --no-install skills add NVIDIA/SkillSpector/skills#{COMMIT} --list", result.stderr)

    def test_a_clash_is_found_when_the_skills_cli_would_list_in_color(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = InstallRepo(folder, {"grill-me": locked(MATT_POCOCK)})

            result = repo.install(SKILLSPECTOR, COMMIT, listing=("grill-me",))

        self.assertEqual(result.returncode, 1)

    def test_a_library_the_skills_cli_lists_no_skills_for_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = InstallRepo(folder, {})

            result = repo.install(SKILLSPECTOR, COMMIT, listing=())

        self.assertIn("listed no skills", result.stderr)

    def test_a_skill_the_same_source_installed_before_is_not_a_clash(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = InstallRepo(folder, {"skill-inspector": locked(SKILLSPECTOR)})

            result = repo.install(SKILLSPECTOR, COMMIT, listing=("skill-inspector",))

        self.assertEqual(result.returncode, 0)


class InstallPstack(unittest.TestCase):
    def install(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = InstallRepo(folder, {"tdd": locked(MATT_POCOCK), "teach": locked(MATT_POCOCK)})
            return repo.install(PSTACK, COMMIT, listing=("tdd", "teach", "why"))

    def installed(self, path, *arguments):
        with tempfile.TemporaryDirectory() as folder:
            repo = InstallRepo(folder, {"why": locked(PSTACK)})
            repo.install(*arguments, listing=("why",))
            return repo.read(path)

    def test_pstack_files_are_fetched_by_exact_path_at_that_commit(self):
        result = self.install()

        self.assertIn(f"https://raw.githubusercontent.com/cursor/plugins/{COMMIT}/pstack/docs/harness/claude-code.md", result.stderr)

    def test_pstack_is_not_fetched_as_a_tarball(self):
        result = self.install()

        self.assertNotIn("codeload", result.stderr)

    def test_pstack_other_harness_guides_are_not_fetched(self):
        result = self.install()

        self.assertNotIn("docs/harness/cursor.md", result.stderr)

    def test_pstack_comment_sicko_agent_is_copied_into_the_claude_code_agents_folder(self):
        content = self.installed(".claude/agents/comment-sicko.md", PSTACK, COMMIT)

        self.assertEqual(content, f"agents/comment-sicko.md at {COMMIT}")

    def test_pstack_agents_are_copied_into_the_claude_code_agents_folder(self):
        content = self.installed(".claude/agents/poteto-agent.md", PSTACK, COMMIT)

        self.assertEqual(content, f"agents/poteto-agent.md at {COMMIT}")

    def test_pstack_readme_is_copied_into_the_pstack_folder(self):
        content = self.installed(".agents/pstack/README.md", PSTACK, COMMIT)

        self.assertEqual(content, f"README.md at {COMMIT}")

    def test_pstack_guide_is_copied_into_the_pstack_folder(self):
        content = self.installed(".agents/pstack/docs/guide/01-setup.md", PSTACK, COMMIT)

        self.assertEqual(content, f"docs/guide/01-setup.md at {COMMIT}")

    def test_pstack_claude_code_harness_guide_is_copied_into_the_pstack_folder(self):
        content = self.installed(".agents/pstack/docs/harness/claude-code.md", PSTACK, COMMIT)

        self.assertEqual(content, f"docs/harness/claude-code.md at {COMMIT}")

    def test_pstack_skills_stay_out_of_the_pstack_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = InstallRepo(folder, {})

            repo.install(PSTACK, COMMIT, listing=("why",))

            self.assertFalse((repo.root / ".agents" / "pstack" / "skills").exists())

    def test_an_install_overwrites_a_pstack_doc_already_there(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = InstallRepo(folder, {})
            (repo.root / ".agents" / "pstack").mkdir(parents=True)
            (repo.root / ".agents" / "pstack" / "README.md").write_text("older")

            repo.install(PSTACK, COMMIT, listing=("why",))

            self.assertEqual(repo.read(".agents/pstack/README.md"), f"README.md at {COMMIT}")

    def test_an_install_deletes_nothing_in_the_pstack_folder_by_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = InstallRepo(folder, {})
            (repo.root / ".agents" / "pstack").mkdir(parents=True)
            (repo.root / ".agents" / "pstack" / "notes.md").write_text("kept")

            repo.install(PSTACK, COMMIT, listing=("why",))

            self.assertEqual(repo.read(".agents/pstack/notes.md"), "kept")

    def test_the_restore_copies_pstack_agents_at_the_commit_the_lock_records(self):
        content = self.installed(".claude/agents/poteto-agent.md")

        self.assertEqual(content, f"agents/poteto-agent.md at {COMMIT}")

    def test_the_restore_keeps_a_pstack_file_that_is_already_there(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = InstallRepo(folder, {"why": locked(PSTACK)})
            (repo.root / ".claude" / "agents").mkdir(parents=True)
            (repo.root / ".claude" / "agents" / "poteto-agent.md").write_text("already there")

            repo.install()

            self.assertEqual(repo.read(".claude/agents/poteto-agent.md"), "already there")

    def test_the_restore_copies_a_missing_pstack_doc_beside_ones_already_there(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = InstallRepo(folder, {"why": locked(PSTACK)})
            (repo.root / ".agents" / "pstack").mkdir(parents=True)
            (repo.root / ".agents" / "pstack" / "README.md").write_text("already there")

            repo.install()

            self.assertEqual(repo.read(".agents/pstack/docs/harness/claude-code.md"), f"docs/harness/claude-code.md at {COMMIT}")

    def test_a_restore_without_pstack_in_the_lock_fetches_nothing_from_it(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = InstallRepo(folder, {"tdd": locked(MATT_POCOCK)})

            result = repo.install()

        self.assertNotIn("raw.githubusercontent.com/cursor/plugins", result.stderr)

    def test_pstack_skills_are_listed_by_the_skills_cli_at_that_commit(self):
        result = self.install()

        self.assertIn(f"npx --no-install skills add cursor/plugins/pstack#{COMMIT} --list", result.stderr)

    def test_a_declared_rename_is_not_a_clash(self):
        result = self.install()

        self.assertEqual(result.returncode, 0)

    def test_pstack_adds_every_skill_but_the_renamed_ones_at_that_commit_for_claude_code_and_universal(self):
        result = self.install()

        self.assertIn(f"npx --no-install skills add cursor/plugins/pstack#{COMMIT} --skill * --exclude tdd teach --agent claude-code universal --yes", result.stdout)

    def test_pstack_adds_its_tdd_as_pstack_tdd(self):
        result = self.install()

        self.assertIn(f"npx --no-install skills add cursor/plugins/pstack#{COMMIT} --skill tdd --rename pstack-tdd --agent claude-code universal --yes", result.stdout)

    def test_pstack_adds_its_teach_as_pstack_teach(self):
        result = self.install()

        self.assertIn(f"npx --no-install skills add cursor/plugins/pstack#{COMMIT} --skill teach --rename pstack-teach --agent claude-code universal --yes", result.stdout)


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
