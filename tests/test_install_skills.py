import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "install-skills.sh"
COMMIT = "0123456789abcdef0123456789abcdef01234567"
MATT_POCOCK = "mattpocock/skills"
SKILLSPECTOR = "NVIDIA/SkillSpector"
STUB = """#!/usr/bin/env bash
echo "{name} $*"
echo "{name} ran in $PWD"
echo "{name} DO_NOT_TRACK=${{DO_NOT_TRACK:-}}"
"""


def install_skills(*arguments):
    with tempfile.TemporaryDirectory() as stubs:
        for name in ("npm", "npx"):
            stub = pathlib.Path(stubs) / name
            stub.write_text(STUB.format(name=name))
            stub.chmod(0o755)
        return subprocess.run(
            ["bash", str(SCRIPT), *arguments],
            cwd=stubs,
            env={**os.environ, "PATH": f"{stubs}:{os.environ['PATH']}"},
            capture_output=True,
            text=True,
        )


class InstallSkills(unittest.TestCase):
    def test_a_commit_adds_the_engineering_bucket_at_that_commit_for_claude_code_and_universal(self):
        result = install_skills(MATT_POCOCK, COMMIT)

        self.assertIn(f"npx --no-install skills add mattpocock/skills/skills/engineering#{COMMIT} --skill * --agent claude-code universal --yes", result.stdout)

    def test_a_commit_adds_the_productivity_bucket_at_that_commit_for_claude_code_and_universal(self):
        result = install_skills(MATT_POCOCK, COMMIT)

        self.assertIn(f"npx --no-install skills add mattpocock/skills/skills/productivity#{COMMIT} --skill * --agent claude-code universal --yes", result.stdout)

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

    def test_no_commit_restores_claude_code_and_universal_from_the_lock_without_changing_it(self):
        result = install_skills()

        self.assertIn("npx --no-install skills install --frozen-lockfile --agent claude-code universal", result.stdout)

    def test_the_restore_runs_with_telemetry_off(self):
        result = install_skills()

        self.assertIn("npx DO_NOT_TRACK=1", result.stdout)

    def test_a_tag_is_refused_since_it_can_move(self):
        result = install_skills(MATT_POCOCK, "v1.3.2")

        self.assertEqual(result.returncode, 1)

    def test_a_refused_commit_names_the_full_commit_it_needs(self):
        result = install_skills(MATT_POCOCK, "v1.3.2")

        self.assertIn("full commit", result.stderr)

    def test_a_refused_commit_installs_nothing(self):
        result = install_skills(MATT_POCOCK, "v1.3.2")

        self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
