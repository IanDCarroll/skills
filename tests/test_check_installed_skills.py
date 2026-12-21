import json
import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "hooks" / "check-installed-skills.py"
NPX = """#!/usr/bin/env bash
here="$(dirname "$0")"
echo "called with: $* in $PWD DO_NOT_TRACK=${DO_NOT_TRACK:-}" >> "$here/npx.log"
env > "$here/npx.env"
case " $* " in
  *" list "*) [ -f "$here/list-exit" ] && { echo "skills not found" >&2; exit "$(cat "$here/list-exit")"; }; cat "$here/list.json" ;;
  *" install "*)
    [ -f "$here/install-error" ] && cat "$here/install-error" >&2
    [ -f "$here/list-after-install.json" ] && cp "$here/list-after-install.json" "$here/list.json"
    [ -f "$here/install-exit" ] && exit "$(cat "$here/install-exit")"
    exit 0
    ;;
esac
"""
CURL = """#!/usr/bin/env bash
here="$(dirname "$0")"
echo "curl $*" >> "$here/curl.log"
[ -f "$here/curl-error" ] && { cat "$here/curl-error" >&2; exit 22; }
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
COMMIT = "0123456789abcdef0123456789abcdef01234567"
PSTACK_LOCK = {"skills": {"why": {"source": "cursor/plugins", "sourceType": "github", "commit": COMMIT}}}
CROSS_LIBRARY_LOCK = {"skills": {"tdd": {"source": "mattpocock/skills", "sourceType": "github", "commit": COMMIT}, "poteto-help": {"source": "cursor/plugins", "sourceType": "github", "commit": COMMIT}}}


def row(name, status):
    return {"name": name, "scope": "project", "source": "mattpocock/skills", "status": status}


def warning(result):
    return json.loads(result.stdout)["systemMessage"]


def call(session, command):
    return next(line for line in session.npx_calls.splitlines() if command in line)


class Session:
    """A project, with a stub standing in for each of curl and npx. Each stub reads what to do from files beside it, since the hook hands the
    skills CLI only the short environment."""

    def __init__(self, folder):
        self.folder = pathlib.Path(folder).resolve()
        self.project = self.folder / "project"
        self.stubs = self.folder / "stubs"
        for path in (self.project, self.stubs):
            path.mkdir()
        (self.project / "skills-lock.json").write_text('{"skills": {}}')
        for name, body in (("npx", NPX), ("curl", CURL)):
            stub = self.stubs / name
            stub.write_text(body)
            stub.chmod(0o755)
        for log in ("npx.log", "curl.log"):
            (self.stubs / log).touch()
        self.listed([])
        self.environment = {}

    def stub_file(self, name, text):
        (self.stubs / name).write_text(text)

    def listed(self, rows):
        self.stub_file("list.json", json.dumps(rows))

    def listed_after_install(self, rows):
        self.stub_file("list-after-install.json", json.dumps(rows))

    def start(self):
        payload = {"hook_event_name": "SessionStart", "source": "startup", "cwd": str(self.project)}
        result = subprocess.run(
            ["python3", str(SCRIPT)],
            input=json.dumps(payload),
            env={**os.environ, "PATH": f"{self.stubs}:{os.environ['PATH']}", **self.environment},
            capture_output=True,
            text=True,
        )
        self.npx_calls = (self.stubs / "npx.log").read_text()
        self.curl_calls = (self.stubs / "curl.log").read_text()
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

    def test_the_skills_cli_never_sees_a_token_in_the_session_s_environment(self):
        self.session.environment["GITHUB_TOKEN"] = "planted-token"

        self.session.start()

        self.assertFalse("planted-token" in (self.session.stubs / "npx.env").read_text())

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
        self.session.stub_file("install-exit", "1")

        result = self.session.start()

        self.assertIn("tdd (missing)", warning(result))

    def test_a_restored_install_says_nothing(self):
        self.session.listed([row("tdd", "missing")])
        self.session.listed_after_install([row("tdd", "tracked")])

        result = self.session.start()

        self.assertEqual(result.stdout, "")

    def test_a_failed_restore_says_what_the_skills_cli_reported(self):
        self.session.listed([row("tdd", "missing")])
        self.session.stub_file("install-exit", "1")
        self.session.stub_file("install-error", "hash mismatch for tdd")

        result = self.session.start()

        self.assertIn("hash mismatch for tdd", warning(result))

    def test_a_failed_restore_lets_the_session_start(self):
        self.session.listed([row("tdd", "missing")])
        self.session.stub_file("install-exit", "1")

        result = self.session.start()

        self.assertEqual(result.returncode, 0)

    def test_missing_pstack_agents_are_restored_at_the_commit_the_lock_records(self):
        (self.session.project / "skills-lock.json").write_text(json.dumps(PSTACK_LOCK))

        self.session.start()

        self.assertEqual((self.session.project / ".claude" / "agents" / "poteto-agent.md").read_text(), f"agents/poteto-agent.md at {COMMIT}")

    def test_missing_pstack_docs_are_restored_at_the_commit_the_lock_records(self):
        (self.session.project / "skills-lock.json").write_text(json.dumps(PSTACK_LOCK))

        self.session.start()

        self.assertEqual((self.session.project / ".agents" / "pstack" / "docs" / "harness" / "claude-code.md").read_text(), f"docs/harness/claude-code.md at {COMMIT}")

    def test_a_project_without_pstack_in_its_lock_fetches_nothing_from_it(self):
        self.session.start()

        self.assertEqual(self.session.curl_calls, "")

    def test_a_failed_pstack_restore_says_what_failed(self):
        (self.session.project / "skills-lock.json").write_text(json.dumps(PSTACK_LOCK))
        self.session.stub_file("curl-error", "curl: (22) The requested URL returned error: 404")

        result = self.session.start()

        self.assertIn("returned error: 404", warning(result))

    def test_a_failed_pstack_restore_lets_the_session_start(self):
        (self.session.project / "skills-lock.json").write_text(json.dumps(PSTACK_LOCK))
        self.session.stub_file("curl-error", "curl: (22) The requested URL returned error: 404")

        result = self.session.start()

        self.assertEqual(result.returncode, 0)

    def unreviewed_reference(self):
        (self.session.project / "skills-lock.json").write_text(json.dumps(CROSS_LIBRARY_LOCK))
        (self.session.project / ".agents" / "skills" / "poteto-help").mkdir(parents=True)
        (self.session.project / ".agents" / "skills" / "poteto-help" / "SKILL.md").write_text("Run `/tdd`.\n")

    def test_an_unreviewed_reference_to_another_library_s_skill_is_named_in_a_warning(self):
        self.unreviewed_reference()

        result = self.session.start()

        self.assertIn("poteto-help/SKILL.md:1 slash tdd", warning(result))

    def test_an_unreviewed_reference_s_warning_gives_the_record_command_by_the_script_s_absolute_path(self):
        self.unreviewed_reference()

        result = self.session.start()

        self.assertIn(f"python3 {ROOT / 'scripts' / 'cross_library_references.py'} record", warning(result))

    def test_an_unreviewed_reference_lets_the_session_start(self):
        self.unreviewed_reference()

        result = self.session.start()

        self.assertEqual(result.returncode, 0)

    def test_a_project_without_a_lock_is_not_checked(self):
        (self.session.project / "skills-lock.json").unlink()

        self.session.start()

        self.assertEqual(self.session.npx_calls, "")

    def test_a_project_without_a_lock_says_nothing(self):
        (self.session.project / "skills-lock.json").unlink()

        result = self.session.start()

        self.assertEqual(result.stdout, "")

    def test_a_skills_cli_that_cannot_run_has_a_warning_saying_how_to_install_it(self):
        self.session.stub_file("list-exit", "1")

        result = self.session.start()

        self.assertIn("npm ci --ignore-scripts --no-fund", warning(result))

    def test_a_skills_cli_that_cannot_run_lets_the_session_start(self):
        self.session.stub_file("list-exit", "1")

        result = self.session.start()

        self.assertEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
