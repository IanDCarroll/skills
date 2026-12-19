import importlib.util
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "engineering" / "skill-vetting"
sys.path.insert(0, str(SKILL))
spec = importlib.util.spec_from_file_location("vetting", SKILL / "vetting.py")
vetting = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vetting)
spec = importlib.util.spec_from_file_location("test_provenance", ROOT / "tests" / "test_provenance.py")
provenance_tests = importlib.util.module_from_spec(spec)
spec.loader.exec_module(provenance_tests)


class ScanCommand(unittest.TestCase):
    def test_a_scan_is_static_by_default(self):
        arguments, _ = vetting.scan_command("skillspector", pathlib.Path("tree"), second_opinion=False, environment={})

        self.assertIn("--no-llm", arguments)

    def test_a_second_opinion_runs_the_model_stage(self):
        arguments, _ = vetting.scan_command("skillspector", pathlib.Path("tree"), second_opinion=True, environment={})

        self.assertNotIn("--no-llm", arguments)

    def test_a_second_opinion_uses_the_local_claude_login(self):
        _, environment = vetting.scan_command("skillspector", pathlib.Path("tree"), second_opinion=True, environment={})

        self.assertEqual(environment["SKILLSPECTOR_PROVIDER"], "claude_cli")

    def test_a_static_scan_names_no_model_provider(self):
        _, environment = vetting.scan_command("skillspector", pathlib.Path("tree"), second_opinion=False, environment={"SKILLSPECTOR_PROVIDER": "nv_build"})

        self.assertNotIn("SKILLSPECTOR_PROVIDER", environment)

    def test_a_scan_sends_no_tracing(self):
        inherited = {"LANGCHAIN_TRACING_V2": "true", "LANGSMITH_TRACING": "true"}

        _, environment = vetting.scan_command("skillspector", pathlib.Path("tree"), second_opinion=False, environment=inherited)

        self.assertEqual([name for name in inherited if name in environment], [])


def issue(rule, severity, file, line, finding):
    return {"id": rule, "severity": severity, "location": {"file": file, "start_line": line}, "finding": finding}


def report(*issues, recommendation="SAFE", complete=True, model_requested=False):
    return {
        "execution_successful": True,
        "analysis_completeness": {"is_complete": complete, "status": "complete" if complete else "partial"},
        "risk_assessment": {"score": 0, "recommendation": recommendation, "max_issue_severity": "NONE"},
        "issues": list(issues),
        "metadata": {"llm_requested": model_requested},
    }


class Findings(unittest.TestCase):
    def test_a_finding_is_reported_with_its_file(self):
        scanned = report(issue("AR1", "HIGH", "skills/a/SKILL.md", 9, "always answer"))

        lines = vetting.finding_lines(scanned)

        self.assertIn("skills/a/SKILL.md:9", lines[0])

    def test_a_finding_is_reported_with_its_severity(self):
        scanned = report(issue("AR1", "HIGH", "skills/a/SKILL.md", 9, "always answer"))

        lines = vetting.finding_lines(scanned)

        self.assertIn("HIGH", lines[0])

    def test_each_finding_gets_its_own_line(self):
        scanned = report(issue("AR1", "HIGH", "a.md", 1, "one"), issue("SC4", "CRITICAL", "package-lock.json", 5, "two"))

        lines = vetting.finding_lines(scanned)

        self.assertEqual(len(lines), 2)


class RecordingScanner:
    """Stands in for SkillSpector: records what each scan saw and returns a set report."""

    def __init__(self, exit_code=0, scanned=None):
        self.scan = vetting.Scan(exit_code, scanned or report())
        self.calls = []

    def __call__(self, tree, second_opinion):
        self.calls.append({"skill": (tree / "SKILL.md").read_text(), "second_opinion": second_opinion})
        return self.scan


def make_moved_upstream(test):
    """An upstream repo whose main has moved one commit past its release."""
    upstream, release = provenance_tests.make_upstream_with_files(test, {"SKILL.md": "release\n"})
    (upstream / "SKILL.md").write_text("moved\n")
    provenance_tests.git(upstream, "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "--quiet", "-am", "Moved")
    later = provenance_tests.git(upstream, "rev-parse", "HEAD")
    return upstream, release, later


class Vet(unittest.TestCase):
    def setUp(self):
        self.upstream, self.release, self.later = make_moved_upstream(self)
        self.scanner = RecordingScanner()

    def vet(self, repo, commit, **options):
        host = provenance_tests.StubHost(self.upstream, repo)
        return vetting.vet(host, self.scanner, repo, commit, provenance_tests.temporary_directory(self), **options)

    def test_the_scan_sees_the_approved_commit_after_the_branch_moves(self):
        self.vet("example/skills", self.release)

        self.assertEqual(self.scanner.calls[0]["skill"], "release\n")

    def test_a_branch_name_is_not_scanned(self):
        self.vet("example/skills", "main")

        self.assertEqual(self.scanner.calls, [])

    def test_a_marketplace_s_commit_is_the_one_scanned(self):
        self.vet("example/skills", self.release, marketplace_commit=self.later)

        self.assertEqual(self.scanner.calls[0]["skill"], "moved\n")

    def test_a_failed_provenance_check_means_no_scan(self):
        self.vet("examp1e/skills", self.release, maintainer="example")

        self.assertEqual(self.scanner.calls, [])

    def test_a_scan_is_static_unless_a_second_opinion_is_asked_for(self):
        self.vet("example/skills", self.release)

        self.assertEqual([call["second_opinion"] for call in self.scanner.calls], [False])

    def test_a_second_opinion_follows_the_static_scan(self):
        self.vet("example/skills", self.release, second_opinion=True)

        self.assertEqual([call["second_opinion"] for call in self.scanner.calls], [False, True])


if __name__ == "__main__":
    unittest.main()
