import contextlib
import importlib.util
import io
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "engineering" / "skill-vetting"
sys.path.insert(0, str(SKILL))
spec = importlib.util.spec_from_file_location("baseline", SKILL / "baseline.py")
baseline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(baseline)
spec = importlib.util.spec_from_file_location("test_vetting", ROOT / "tests" / "test_vetting.py")
vetting_tests = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vetting_tests)
provenance_tests = vetting_tests.provenance_tests
issue, report, skip, RecordingScanner = vetting_tests.issue, vetting_tests.report, vetting_tests.skip, vetting_tests.RecordingScanner


class Build(unittest.TestCase):
    def setUp(self):
        self.upstream, self.release = provenance_tests.make_upstream_with_files(self, {"SKILL.md": "release\n"})

    def build(self, scanner, repo="example/skills", maintainer=None):
        host = provenance_tests.StubHost(self.upstream, repo)
        return baseline.build(host, scanner, [baseline.Reference(repo, self.release, maintainer=maintainer)], provenance_tests.temporary_directory(self))

    def test_a_baseline_holds_each_rule_and_surface_once(self):
        scanner = RecordingScanner(1, report(issue("RP1", "MEDIUM", "a.md", 1, "x", "docs"), issue("RP1", "MEDIUM", "b.md", 9, "y", "docs")))

        _, built = self.build(scanner)

        self.assertEqual(built["findings"], [{"rule": "RP1", "surface": "docs"}])

    def test_a_baseline_leaves_out_dependency_findings(self):
        scanner = RecordingScanner(1, report(issue("SC4", "CRITICAL", "package-lock.json", 5, "cross-spawn", "config")))

        _, built = self.build(scanner)

        self.assertEqual(built["findings"], [])

    def test_a_baseline_holds_each_kind_of_skip_once(self):
        scanner = RecordingScanner(0, report(complete=False, skipped=[skip("a.ts", "static_parse_limit"), skip("b.ts", "static_parse_limit")], excluded=[skip("AGENTS.md", "not_regular_file")]))

        _, built = self.build(scanner)

        self.assertEqual(built["skip_kinds"], ["not_regular_file", "static_parse_limit"])

    def test_a_baseline_records_the_commits_it_was_built_from(self):
        _, built = self.build(RecordingScanner())

        self.assertEqual(built["libraries"], [{"repo": "example/skills", "commit": self.release, "folder": None}])

    def test_a_new_baseline_is_unreviewed(self):
        _, built = self.build(RecordingScanner())

        self.assertFalse(built["reviewed"])

    def test_a_failed_provenance_check_builds_no_baseline(self):
        _, built = self.build(RecordingScanner(), repo="examp1e/skills", maintainer="example")

        self.assertIsNone(built)

    def test_a_scan_skillspector_could_not_finish_builds_no_baseline(self):
        _, built = self.build(RecordingScanner(2, {}))

        self.assertIsNone(built)


class ReferenceArgument(unittest.TestCase):
    def test_a_reference_names_its_repo_and_commit(self):
        reference = baseline.reference("example/skills@" + "a" * 40)

        self.assertEqual((reference.repo, reference.commit, reference.folder), ("example/skills", "a" * 40, None))

    def test_a_reference_may_name_its_folder(self):
        reference = baseline.reference("example/plugins@" + "a" * 40 + ":library")

        self.assertEqual(reference.folder, "library")


class BuildCommand(unittest.TestCase):
    def setUp(self):
        self.upstream, self.release = provenance_tests.make_upstream_with_files(self, {"SKILL.md": "release\n"})
        self.output = provenance_tests.temporary_directory(self) / "reference-baseline.json"

    def run_command(self, repo, scanner):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = baseline.main([f"{repo}@{self.release}", "--output", str(self.output)], provenance_tests.StubHost(self.upstream, repo), scanner)
        return status, output.getvalue()

    def test_a_built_baseline_is_written_to_its_file(self):
        self.run_command("example/skills", RecordingScanner(1, report(issue("RP1", "MEDIUM", "a.md", 1, "x", "docs"))))

        self.assertEqual(json.loads(self.output.read_text())["findings"], [{"rule": "RP1", "surface": "docs"}])

    def test_a_built_baseline_is_reported_unreviewed(self):
        _, output = self.run_command("example/skills", RecordingScanner())

        self.assertIn("unreviewed", output.splitlines()[-1])

    def test_a_rebuilt_baseline_keeps_the_recorded_false_positives(self):
        recorded = [{"repo": "example/skills", "rule": "TM1", "file": "hooks/block.sh", "finding": "git reset --hard", "reason": "a list of commands the hook blocks"}]
        self.output.write_text(json.dumps({"reviewed": True, "libraries": [], "findings": [], "false_positives": recorded}))

        self.run_command("example/skills", RecordingScanner())

        self.assertEqual(json.loads(self.output.read_text())["false_positives"], recorded)

    def test_a_reference_that_fails_its_check_writes_no_file(self):
        status, _ = self.run_command("example/skills", RecordingScanner(2, {}))

        self.assertEqual((status, self.output.exists()), (1, False))


if __name__ == "__main__":
    unittest.main()
