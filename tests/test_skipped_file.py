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
spec = importlib.util.spec_from_file_location("skipped_file", SKILL / "skipped_file.py")
skipped_file = importlib.util.module_from_spec(spec)
spec.loader.exec_module(skipped_file)


class RecordCommand(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.records = pathlib.Path(directory.name) / "triage-records.json"
        self.records.write_text(json.dumps({"libraries": [], "categories": [], "false_positives": [], "reviewed_skips": []}))

    def record(self, *options):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = skipped_file.main(["example/skills", "assets/logo.png", "binary_content", "--reason", "a plain image", "--records", str(self.records), *options])
        return status, output.getvalue()

    def test_a_reviewed_skip_is_recorded(self):
        self.record()

        recorded = json.loads(self.records.read_text())["reviewed_skips"]

        self.assertEqual(recorded, [{"repo": "example/skills", "folder": None, "file": "assets/logo.png", "reason_code": "binary_content", "reason": "a plain image"}])

    def test_a_reviewed_skip_names_the_folder_its_library_lives_in(self):
        self.record("--folder", "library")

        recorded = json.loads(self.records.read_text())["reviewed_skips"]

        self.assertEqual(recorded[0]["folder"], "library")

    def test_recording_a_reviewed_skip_keeps_the_false_positives(self):
        false_positives = [{"repo": "example/skills", "folder": None, "rule": "TM1", "file": "hooks/block.sh", "finding": "git reset --hard", "reason": "a list of commands the hook blocks"}]
        self.records.write_text(json.dumps({"libraries": [], "categories": [], "false_positives": false_positives, "reviewed_skips": []}))

        self.record()

        self.assertEqual(json.loads(self.records.read_text())["false_positives"], false_positives)

    def test_a_recorded_skip_is_reported_with_its_library_and_file(self):
        _, output = self.record()

        self.assertIn("RECORDED example/skills assets/logo.png", output.splitlines()[-1])


if __name__ == "__main__":
    unittest.main()
