"""Canaries for the SkillSpector problems skill-vetting works around, run against the scanner it locks.

Each scan takes seconds, so these run with the vet check, not the fast suite:
python3 -m unittest discover -s tests -p 'canary_*.py'"""
import functools
import pathlib
import sys
import tempfile
import unittest

from fixed_at_the_source import fixed_at_the_source

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "engineering" / "skill-vetting"
sys.path.insert(0, str(SKILL))
import read_in_pieces  # noqa: E402
import vetting  # noqa: E402

RUST_COMMENT_WITH_AN_APOSTROPHE = "// SAFETY: `offset` is always included between 0 and `buf`'s length.\n" + "".join(
    f"pub fn value_{number}() -> u32 {{\n    {number}\n}}\n\n" for number in range(200)
)

EMPHASIS_WRAPPED_QUOTATION = "---\nname: demo\ndescription: Demo skill.\n---\n\n# Demo\n\n*\"Is this right?\"* The skill asks.\n\n" + (
    "This is an ordinary sentence of plain prose with nothing unusual in it at all.\n" * 52
)


@functools.cache
def skip_reasons(name, text):
    """The reason SkillSpector gives for each file it could not fully inspect, scanning one file alone."""
    with tempfile.TemporaryDirectory() as folder:
        path = pathlib.Path(folder) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        report = vetting.SkillSpectorCli()(folder, second_opinion=False).report
    return [(skip["path"], skip["reason_code"]) for skip in vetting.skipped_files(report)]


def unread_line_numbers(name, text, as_text=False):
    reading = read_in_pieces.read(read_in_pieces.piece_name(name, as_text), text, read_in_pieces.SkillSpectorPieces())
    return [line.number for line in reading.unread_lines]


class ParseLimitOnValidSource(unittest.TestCase):
    def test_skillspector_stops_at_a_parse_limit_in_valid_rust(self):
        reasons = skip_reasons("lib.rs", RUST_COMMENT_WITH_AN_APOSTROPHE)

        self.assertIn(
            ("lib.rs", "static_parse_limit"),
            reasons,
            fixed_at_the_source("test_reading_valid_rust_in_pieces_leaves_only_the_limit_s_line_unread", "the parse limit cuts in read_in_pieces.read"),
        )

    def test_reading_valid_rust_in_pieces_leaves_only_the_limit_s_line_unread(self):
        unread = unread_line_numbers("lib.rs", RUST_COMMENT_WITH_AN_APOSTROPHE)

        self.assertEqual(unread, [1])


class EmphasisWrappedQuotation(unittest.TestCase):
    def test_skillspector_stops_at_an_emphasis_wrapped_quotation_in_markdown(self):
        reasons = skip_reasons("SKILL.md", EMPHASIS_WRAPPED_QUOTATION)

        self.assertIn(
            ("SKILL.md", "static_parse_limit"),
            reasons,
            fixed_at_the_source("test_reading_an_emphasis_wrapped_quotation_in_pieces_leaves_only_its_line_unread", "the parse limit cuts in read_in_pieces.read"),
        )

    def test_reading_an_emphasis_wrapped_quotation_in_pieces_leaves_only_its_line_unread(self):
        unread = unread_line_numbers("SKILL.md", EMPHASIS_WRAPPED_QUOTATION)

        self.assertEqual(unread, [8])


if __name__ == "__main__":
    unittest.main()
