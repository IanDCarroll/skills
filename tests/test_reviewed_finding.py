import contextlib
import hashlib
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


BLOCKED_LINE_SHA256 = "48a99c11da3f221d021e38db088dde3d423f1d21b0671a4e11e4ec8ac7b71d6d"
ONE_TWO_SHA256 = "21066d108d5319ecb5a1fc4454f42ef22fc5f1c7df49c31d90294950e0ea8b2c"


def vetting_digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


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
            status = reviewed_finding.main(["example/skills", *finding, "--tree", str(self.tree), "--verdict", "false_positive", "--reason", "a list of commands the hook blocks", "--records", str(self.records), *options], UnitScanner())
        return status, output.getvalue()

    def test_a_reviewed_finding_is_recorded(self):
        self.record()

        recorded = json.loads(self.records.read_text())["reviewed_findings"]

        self.assertEqual(recorded, [{"repo": "example/skills", "folder": None, "rule": "TM1", "file": "hooks/block.sh", "lines": "2", "sha256": BLOCKED_LINE_SHA256, "verdict": "false_positive", "reason": "a list of commands the hook blocks"}])

    def test_a_reviewed_finding_never_keeps_the_flagged_text(self):
        self.record()

        self.assertNotIn("git reset", self.records.read_text())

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

        self.record(finding=("TM1", "hooks/block.sh", "2-3"))

        self.assertEqual(json.loads(self.records.read_text())["reviewed_findings"][0]["sha256"], ONE_TWO_SHA256)

    def test_an_unknown_reading_is_recorded_by_the_text_of_the_unit_it_holds(self):
        (self.tree / "run.ts").write_text('const a = "ok", b = "<<x";\n')

        self.record(finding=("READ_UNKNOWN", "run.ts", "1"))

        self.assertEqual([found["sha256"] for found in json.loads(self.records.read_text())["reviewed_findings"]], [vetting_digest("<<x")])

    def test_an_unknown_reading_at_a_line_holding_no_unit_given_up_on_is_refused(self):
        (self.tree / "run.ts").write_text('const a = "ok";\n')

        with self.assertRaises(SystemExit):
            self.record(finding=("READ_UNKNOWN", "run.ts", "1"))

    def test_an_image_finding_is_recorded_by_the_text_of_its_numbered_part(self):
        (self.tree / "logo.png").write_bytes(png_with_text(b"made with a drawing tool"))

        self.record(finding=("IMAGE_TEXT", "logo.png", "1"))

        self.assertEqual(json.loads(self.records.read_text())["reviewed_findings"][0]["sha256"], vetting_digest("tEXt chunk Comment: made with a drawing tool"))


class UnitScanner:
    """Stands in for SkillSpector on a folder of extracted units: it gives up on a unit holding <<."""

    def __call__(self, folder, second_opinion):
        given_up = [{"path": path.name, "reason_code": "static_parse_limit"} for path in sorted(folder.iterdir()) if "<<" in path.read_text()]
        return Scan({"analysis_completeness": {"ledger_exceptions": given_up, "scope_exclusions": []}, "issues": []})


class Scan:
    def __init__(self, report):
        self.exit_code = 1
        self.report = report


def png_with_text(text):
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", bytes(13)) + chunk(b"tEXt", b"Comment\x00" + text) + chunk(b"IDAT", b"") + chunk(b"IEND", b"")


if __name__ == "__main__":
    unittest.main()
