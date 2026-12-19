import json
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
GUARD = ROOT / "hooks" / "guard-git.py"


def run_guard(command):
    payload = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(ROOT)}
    return subprocess.run([sys.executable, str(GUARD)], input=json.dumps(payload), capture_output=True, text=True)


class GuardGit(unittest.TestCase):
    def test_an_ordinary_commit_is_allowed(self):
        result = run_guard('git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 0)

    def test_a_commit_that_skips_hooks_is_blocked(self):
        result = run_guard('git commit --no-verify -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_the_block_message_says_hooks_are_never_skipped(self):
        result = run_guard("git push --no-verify")

        self.assertRegex(result.stderr, r"(?i)never skipped")

    def test_the_block_message_says_to_run_the_failing_check_directly(self):
        result = run_guard("git push --no-verify")

        self.assertRegex(result.stderr, r"(?i)failing check directly")

    def test_the_block_message_says_to_fix_the_cause(self):
        result = run_guard("git push --no-verify")

        self.assertRegex(result.stderr, r"(?i)fix its cause")

    def test_a_chained_command_that_skips_hooks_is_blocked(self):
        result = run_guard("git add . && git -C sub commit --no-verify")

        self.assertEqual(result.returncode, 2)

    def test_a_command_that_only_mentions_the_flag_is_allowed(self):
        result = run_guard('echo "git --no-verify is never used here"')

        self.assertEqual(result.returncode, 0)

    def test_a_commit_message_that_starts_with_a_dash_is_allowed(self):
        result = run_guard('git commit -m "-nothing changes"')

        self.assertEqual(result.returncode, 0)

    def test_the_short_flag_inside_a_cluster_is_blocked(self):
        result = run_guard('git commit -anm "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_dry_run_push_is_allowed(self):
        result = run_guard("git push -n origin feature")

        self.assertEqual(result.returncode, 0)

    def test_a_commit_that_skips_hooks_by_the_short_flag_is_blocked(self):
        result = run_guard('git commit -n -m "Add a thing"')

        self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
