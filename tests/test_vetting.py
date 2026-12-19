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


if __name__ == "__main__":
    unittest.main()
