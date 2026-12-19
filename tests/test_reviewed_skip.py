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
spec = importlib.util.spec_from_file_location("reviewed_skip", SKILL / "reviewed_skip.py")
reviewed_skip = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reviewed_skip)


class RecordCommand(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.records = pathlib.Path(directory.name) / "triage-records.json"
        self.records.write_text(json.dumps({"libraries": [], "categories": [], "reviewed_findings": [], "reviewed_skips": []}))
        self.tree = pathlib.Path(directory.name) / "tree"
        self.tree.mkdir()
        (self.tree / "run.ts").write_text("const é = 1;\nspawn(command);\n")

    def record(self, *options, skipped=("assets/logo.png", "binary_content")):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = reviewed_skip.main(["example/skills", *skipped, "--reason", "a plain image", "--records", str(self.records), *options])
        return status, output.getvalue()

    def test_a_reviewed_skip_is_recorded(self):
        self.record()

        recorded = json.loads(self.records.read_text())["reviewed_skips"]

        self.assertEqual(recorded, [{"repo": "example/skills", "folder": None, "file": "assets/logo.png", "reason_code": "binary_content", "reason": "a plain image"}])

    def test_a_reviewed_skip_names_the_folder_its_library_lives_in(self):
        self.record("--folder", "library")

        recorded = json.loads(self.records.read_text())["reviewed_skips"]

        self.assertEqual(recorded[0]["folder"], "library")

    def test_recording_a_reviewed_skip_keeps_the_reviewed_findings(self):
        reviewed_findings = [{"repo": "example/skills", "folder": None, "rule": "TM1", "file": "hooks/block.sh", "line": "blocked='git reset --hard'", "verdict": "false_positive", "reason": "a list of commands the hook blocks"}]
        self.records.write_text(json.dumps({"libraries": [], "categories": [], "reviewed_findings": reviewed_findings, "reviewed_skips": []}))

        self.record()

        self.assertEqual(json.loads(self.records.read_text())["reviewed_findings"], reviewed_findings)

    def test_a_reviewed_skip_with_a_reported_span_records_the_span_s_text(self):
        self.record("--span", "13", "27", "--tree", str(self.tree), skipped=("run.ts", "static_parse_limit"))

        recorded = json.loads(self.records.read_text())["reviewed_skips"]

        self.assertEqual(recorded[0]["span"], "spawn(command)")

    def test_a_recorded_skip_is_reported_with_its_library_and_file(self):
        _, output = self.record()

        self.assertIn("RECORDED example/skills assets/logo.png", output.splitlines()[-1])


if __name__ == "__main__":
    unittest.main()
