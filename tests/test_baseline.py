import importlib.util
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
issue, report, RecordingScanner = vetting_tests.issue, vetting_tests.report, vetting_tests.RecordingScanner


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

    def test_a_baseline_records_the_commits_it_was_built_from(self):
        _, built = self.build(RecordingScanner())

        self.assertEqual(built["libraries"], [{"repo": "example/skills", "commit": self.release, "folder": None}])

    def test_a_new_baseline_is_unreviewed(self):
        _, built = self.build(RecordingScanner())

        self.assertFalse(built["reviewed"])

    def test_a_failed_provenance_check_builds_no_baseline(self):
        _, built = self.build(RecordingScanner(), repo="examp1e/skills", maintainer="example")

        self.assertIsNone(built)


if __name__ == "__main__":
    unittest.main()
