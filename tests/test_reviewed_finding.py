import contextlib
import importlib.util
import io
import json
import pathlib
import struct
import sys
import tempfile
import unittest
import zlib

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
        self.records.write_text(json.dumps({"libraries": [], "categories": [], "reviewed_findings": []}))
        self.tree = pathlib.Path(directory.name) / "tree"
        (self.tree / "hooks").mkdir(parents=True)
        (self.tree / "hooks" / "block.sh").write_text("#!/bin/sh\n  blocked='git reset --hard'  \n")

    def record(self, *options, finding=("TM1", "hooks/block.sh", "2")):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = reviewed_finding.main(["example/skills", *finding, "--tree", str(self.tree), "--verdict", "false_positive", "--reason", "a list of commands the hook blocks", "--records", str(self.records), *options])
        return status, output.getvalue()

    def test_a_reviewed_finding_is_recorded(self):
        self.record()

        recorded = json.loads(self.records.read_text())["reviewed_findings"]

        self.assertEqual(recorded, [{"repo": "example/skills", "folder": None, "rule": "TM1", "file": "hooks/block.sh", "line": "blocked='git reset --hard'", "verdict": "false_positive", "reason": "a list of commands the hook blocks"}])

    def test_a_reviewed_finding_names_the_folder_its_library_lives_in(self):
        self.record("--folder", "library")

        recorded = json.loads(self.records.read_text())["reviewed_findings"]

        self.assertEqual(recorded[0]["folder"], "library")

    def test_a_recorded_finding_is_reported_with_its_library_and_rule(self):
        _, output = self.record()

        self.assertIn("RECORDED example/skills TM1", output.splitlines()[-1])

    def test_a_finding_judged_real_may_be_recorded_as_accepted(self):
        self.record("--verdict", "accepted")

        recorded = json.loads(self.records.read_text())["reviewed_findings"]

        self.assertEqual(recorded[0]["verdict"], "accepted")

    def test_a_finding_over_a_range_of_lines_is_recorded_with_their_text(self):
        (self.tree / "hooks" / "block.sh").write_text("#!/bin/sh\n  one  \ntwo\nthree\n")

        self.record(finding=("UNREAD_PIECE", "hooks/block.sh", "2-3"))

        self.assertEqual(json.loads(self.records.read_text())["reviewed_findings"][0]["line"], "one\ntwo")

    def test_an_image_finding_is_recorded_with_the_text_of_its_numbered_part(self):
        (self.tree / "logo.png").write_bytes(png_with_text(b"made with a drawing tool"))

        self.record(finding=("IMAGE_TEXT", "logo.png", "1"))

        self.assertIn("made with a drawing tool", json.loads(self.records.read_text())["reviewed_findings"][0]["line"])


def png_with_text(text):
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", bytes(13)) + chunk(b"tEXt", b"Comment\x00" + text) + chunk(b"IDAT", b"") + chunk(b"IEND", b"")


if __name__ == "__main__":
    unittest.main()
