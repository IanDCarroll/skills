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
spec = importlib.util.spec_from_file_location("false_positive", SKILL / "false_positive.py")
false_positive = importlib.util.module_from_spec(spec)
spec.loader.exec_module(false_positive)


class RecordCommand(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.baseline = pathlib.Path(directory.name) / "reference-baseline.json"
        self.baseline.write_text(json.dumps({"reviewed": True, "libraries": [], "findings": []}))

    def record(self, *options):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = false_positive.main(["example/skills", "TM1", "hooks/block.sh", "git reset --hard", "--reason", "a list of commands the hook blocks", "--baseline", str(self.baseline), *options])
        return status, output.getvalue()

    def test_a_false_positive_is_recorded_against_the_baseline(self):
        self.record()

        recorded = json.loads(self.baseline.read_text())["false_positives"]

        self.assertEqual(recorded, [{"repo": "example/skills", "folder": None, "rule": "TM1", "file": "hooks/block.sh", "finding": "git reset --hard", "reason": "a list of commands the hook blocks"}])

    def test_a_false_positive_names_the_folder_its_library_lives_in(self):
        self.record("--folder", "library")

        recorded = json.loads(self.baseline.read_text())["false_positives"]

        self.assertEqual(recorded[0]["folder"], "library")

    def test_recording_a_false_positive_keeps_the_baseline_s_findings(self):
        self.baseline.write_text(json.dumps({"reviewed": True, "libraries": [], "findings": [{"rule": "RP1", "surface": "docs"}]}))

        self.record()

        self.assertEqual(json.loads(self.baseline.read_text())["findings"], [{"rule": "RP1", "surface": "docs"}])

    def test_a_recorded_false_positive_is_reported_with_its_library_and_rule(self):
        _, output = self.record()

        self.assertIn("RECORDED example/skills TM1", output.splitlines()[-1])


if __name__ == "__main__":
    unittest.main()
