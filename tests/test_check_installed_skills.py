import json
import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "hooks" / "check-installed-skills.py"
NPX = """#!/usr/bin/env bash
echo "npx $* in $PWD DO_NOT_TRACK=${DO_NOT_TRACK:-}" >> "$STUB_LOG"
case " $* " in
  *" list "*) [ -n "${STUB_LIST_EXIT:-}" ] && { echo "skills not found" >&2; exit "$STUB_LIST_EXIT"; }; cat "$STUB_LIST" ;;
  *" install "*) echo "${STUB_INSTALL_ERROR:-}" >&2; [ -f "$STUB_LIST_AFTER_INSTALL" ] && cp "$STUB_LIST_AFTER_INSTALL" "$STUB_LIST"; exit "${STUB_INSTALL_EXIT:-0}" ;;
esac
"""


def row(name, status):
    return {"name": name, "scope": "project", "source": "mattpocock/skills", "status": status}


def warning(result):
    return json.loads(result.stdout)["systemMessage"]


def call(session, command):
    return next(line for line in session.npx_calls.splitlines() if command in line)


class Session:
    def __init__(self, folder):
        self.folder = pathlib.Path(folder).resolve()
        self.project = self.folder / "project"
        self.home = self.folder / "home"
        self.stubs = self.folder / "stubs"
        for path in (self.project, self.home, self.stubs):
            path.mkdir()
        (self.project / "skills-lock.json").write_text('{"skills": {}}')
        npx = self.stubs / "npx"
        npx.write_text(NPX)
        npx.chmod(0o755)
        self.log = self.folder / "npx.log"
        self.log.touch()
        self.listed([])
        self.environment = {}

    def listed(self, rows):
        (self.folder / "list.json").write_text(json.dumps(rows))

    def listed_after_install(self, rows):
        (self.folder / "list-after-install.json").write_text(json.dumps(rows))

    def personal_skill(self, name):
        (self.home / ".claude" / "skills" / name).mkdir(parents=True)

    def start(self):
        payload = {"hook_event_name": "SessionStart", "source": "startup", "cwd": str(self.project)}
        result = subprocess.run(
            ["python3", str(SCRIPT)],
            input=json.dumps(payload),
            env={
                **os.environ,
                "PATH": f"{self.stubs}:{os.environ['PATH']}",
                "HOME": str(self.home),
                "STUB_LOG": str(self.log),
                "STUB_LIST": str(self.folder / "list.json"),
                "STUB_LIST_AFTER_INSTALL": str(self.folder / "list-after-install.json"),
                **self.environment,
            },
            capture_output=True,
            text=True,
        )
        self.npx_calls = self.log.read_text()
        return result


class CheckInstalledSkills(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.session = Session(folder.name)

    def test_missing_skills_are_restored_from_the_lock_for_claude_code_and_universal(self):
        self.session.listed([row("tdd", "missing")])

        self.session.start()

        self.assertIn("skills install --frozen-lockfile --agent claude-code universal", self.session.npx_calls)

    def test_the_restore_runs_with_telemetry_off(self):
        self.session.listed([row("tdd", "missing")])

        self.session.start()

        self.assertIn("DO_NOT_TRACK=1", call(self.session, "skills install"))

    def test_a_matching_install_says_nothing(self):
        self.session.listed([row("tdd", "tracked")])

        result = self.session.start()

        self.assertEqual(result.stdout, "")

    def test_a_matching_install_is_not_reinstalled(self):
        self.session.listed([row("tdd", "tracked")])

        self.session.start()

        self.assertNotIn("skills install", self.session.npx_calls)

    def test_a_modified_skill_is_named_in_a_drift_warning(self):
        self.session.listed([row("tdd", "modified"), row("grilling", "tracked")])

        result = self.session.start()

        self.assertIn("tdd (modified)", warning(result))

    def test_a_skill_the_lock_does_not_record_is_named_in_a_drift_warning(self):
        self.session.listed([row("homemade", "untracked")])

        result = self.session.start()

        self.assertIn("homemade (untracked)", warning(result))

    def test_the_restore_runs_in_the_project(self):
        self.session.listed([row("tdd", "missing")])

        self.session.start()

        self.assertIn(f"in {self.session.project} ", call(self.session, "skills install"))

    def test_a_skill_the_lock_does_not_record_has_a_warning_saying_how_to_remove_it(self):
        self.session.listed([row("homemade", "untracked")])

        result = self.session.start()

        self.assertIn("skills remove homemade --yes", warning(result))

    def test_a_drift_warning_says_how_to_restore_the_lock(self):
        self.session.listed([row("tdd", "modified")])

        result = self.session.start()

        self.assertIn("install --frozen-lockfile --force", warning(result))

    def test_a_skill_still_missing_after_the_restore_is_named_in_a_drift_warning(self):
        self.session.listed([row("tdd", "missing")])
        self.session.environment["STUB_INSTALL_EXIT"] = "1"

        result = self.session.start()

        self.assertIn("tdd (missing)", warning(result))

    def test_a_restored_install_says_nothing(self):
        self.session.listed([row("tdd", "missing")])
        self.session.listed_after_install([row("tdd", "tracked")])

        result = self.session.start()

        self.assertEqual(result.stdout, "")

    def test_a_failed_restore_says_what_the_skills_cli_reported(self):
        self.session.listed([row("tdd", "missing")])
        self.session.environment["STUB_INSTALL_EXIT"] = "1"
        self.session.environment["STUB_INSTALL_ERROR"] = "hash mismatch for tdd"

        result = self.session.start()

        self.assertIn("hash mismatch for tdd", warning(result))

    def test_a_failed_restore_lets_the_session_start(self):
        self.session.listed([row("tdd", "missing")])
        self.session.environment["STUB_INSTALL_EXIT"] = "1"

        result = self.session.start()

        self.assertEqual(result.returncode, 0)

    def test_a_project_without_a_lock_is_not_checked(self):
        (self.session.project / "skills-lock.json").unlink()

        self.session.start()

        self.assertEqual(self.session.npx_calls, "")

    def test_a_skills_cli_that_cannot_run_has_a_warning_saying_how_to_install_it(self):
        self.session.environment["STUB_LIST_EXIT"] = "1"

        result = self.session.start()

        self.assertIn("npm ci --ignore-scripts --no-fund", warning(result))

    def test_a_skills_cli_that_cannot_run_lets_the_session_start(self):
        self.session.environment["STUB_LIST_EXIT"] = "1"

        result = self.session.start()

        self.assertEqual(result.returncode, 0)

    def test_a_personal_skill_is_named_in_a_warning(self):
        self.session.listed([row("tdd", "tracked")])
        self.session.personal_skill("tdd")

        result = self.session.start()

        self.assertIn("tdd", warning(result))

    def test_a_personal_skill_warning_says_it_shadows_the_project_copy(self):
        self.session.personal_skill("tdd")

        result = self.session.start()

        self.assertIn("shadows", warning(result))

    def test_a_personal_skill_warning_says_how_to_install_it_per_project(self):
        self.session.personal_skill("tdd")

        result = self.session.start()

        self.assertIn("docs/adopting-skills.md", warning(result))

    def test_a_personal_skill_is_named_in_a_project_without_a_lock(self):
        (self.session.project / "skills-lock.json").unlink()
        self.session.personal_skill("tdd")

        result = self.session.start()

        self.assertIn("tdd", warning(result))


if __name__ == "__main__":
    unittest.main()
