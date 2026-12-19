import contextlib
import importlib.util
import io
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "engineering" / "skill-vetting"
sys.path.insert(0, str(SKILL))
spec = importlib.util.spec_from_file_location("reviewed_finding", SKILL / "reviewed_finding.py")
reviewed_finding = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reviewed_finding)


class RecordCommand(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.records = pathlib.Path(directory.name) / "triage-records.json"
        self.records.write_text(json.dumps({"libraries": [], "categories": [], "reviewed_findings": [], "reviewed_skips": []}))
        self.tree = pathlib.Path(directory.name) / "tree"
        (self.tree / "hooks").mkdir(parents=True)
        (self.tree / "hooks" / "block.sh").write_text("#!/bin/sh\n  blocked='git reset --hard'  \n")

    def record(self, *options):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = reviewed_finding.main(["example/skills", "TM1", "hooks/block.sh", "2", "--tree", str(self.tree), "--verdict", "false_positive", "--reason", "a list of commands the hook blocks", "--records", str(self.records), *options])
        return status, output.getvalue()

    def test_a_reviewed_finding_is_recorded(self):
        self.record()

        recorded = json.loads(self.records.read_text())["reviewed_findings"]

        self.assertEqual(recorded, [{"repo": "example/skills", "folder": None, "rule": "TM1", "file": "hooks/block.sh", "line": "blocked='git reset --hard'", "verdict": "false_positive", "reason": "a list of commands the hook blocks"}])

    def test_a_reviewed_finding_names_the_folder_its_library_lives_in(self):
        self.record("--folder", "library")

        recorded = json.loads(self.records.read_text())["reviewed_findings"]

        self.assertEqual(recorded[0]["folder"], "library")

    def test_recording_a_reviewed_finding_keeps_the_reviewed_skips(self):
        skips = [{"repo": "example/skills", "folder": None, "file": "assets/logo.png", "reason_code": "binary_content", "reason": "a plain image"}]
        self.records.write_text(json.dumps({"libraries": [], "categories": [], "reviewed_findings": [], "reviewed_skips": skips}))

        self.record()

        self.assertEqual(json.loads(self.records.read_text())["reviewed_skips"], skips)

    def test_a_recorded_finding_is_reported_with_its_library_and_rule(self):
        _, output = self.record()

        self.assertIn("RECORDED example/skills TM1", output.splitlines()[-1])

    def test_a_finding_judged_real_may_be_recorded_as_accepted(self):
        self.record("--verdict", "accepted")

        recorded = json.loads(self.records.read_text())["reviewed_findings"]

        self.assertEqual(recorded[0]["verdict"], "accepted")


if __name__ == "__main__":
    unittest.main()
