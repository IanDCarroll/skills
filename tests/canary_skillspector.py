"""Canaries for the SkillSpector problems skill-vetting works around, run against the scanner it locks.

Each scan takes seconds, so these run with the vet check, not the fast suite:
python3 -m unittest discover -s tests -p 'canary_*.py'"""
import functools
import json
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

EIGHT_KILOBYTES_OF_TYPESCRIPT = "".join(f"export const value{number}: number = {number};\n" for number in range(235))
TYPESCRIPT_REMOVAL_VERB_LITERAL = 'export type Mode = "include" | "omit";\n\n' + EIGHT_KILOBYTES_OF_TYPESCRIPT

TRIAGED_TYPESCRIPT_LITERALS = {
    "skills/poteto-mode/scripts/watch-pr/policy.ts": 'export type Fetch = "include" | "omit";\n',
    "skills/poteto-mode/scripts/watch-pr/policy.test.ts": 'const cases = [{ credentials: "omit" }];\n',
    "skills/statechart/scripts/run.ts": 'const child = spawn(file, args, { stdio: ["ignore", ...fds] });\n',
    "skills/statechart/scripts/test/cli.test.ts": 'const result = spawnSync(file, args, { stdio: "ignore" });\n',
    "skills/statechart/scripts/test/lean-attribute.test.ts": 'test("drop no-op wrappers", () => {});\n',
    "skills/statechart/scripts/test/lean-view.test.ts": 'test("strip empty views", () => {});\n',
}
"""Each triage record that passes a pstack file's obfuscated instruction text skip, with the kind of literal its reason names."""


@functools.cache
def skips(name, text):
    """SkillSpector's record of each file it could not fully inspect, scanning one file alone."""
    with tempfile.TemporaryDirectory() as folder:
        path = pathlib.Path(folder) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        report = vetting.SkillSpectorCli()(folder, second_opinion=False).report
    return vetting.skipped_files(report)


def skip_reasons(name, text):
    return [(skip["path"], skip["reason_code"]) for skip in skips(name, text)]


def reading(name, text, as_text=False):
    return read_in_pieces.read(read_in_pieces.piece_name(name, as_text), text, read_in_pieces.PieceScanner(vetting.SkillSpectorCli()))


def unread_line_numbers(name, text):
    return [line.number for line in reading(name, text).unread_lines]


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


class TypeScriptLiteralReadAsObfuscatedText(unittest.TestCase):
    def test_skillspector_reads_a_typescript_removal_verb_literal_as_obfuscated_text(self):
        reasons = skip_reasons("demo.ts", TYPESCRIPT_REMOVAL_VERB_LITERAL)

        self.assertIn(
            ("demo.ts", "obfuscated_instruction_text"),
            reasons,
            fixed_at_the_source("test_reading_a_typescript_removal_verb_literal_in_halves_leaves_nothing_to_read_by_eye", "the halving read in read_in_pieces.read"),
        )

    def test_reading_a_typescript_removal_verb_literal_in_halves_leaves_nothing_to_read_by_eye(self):
        leads = reading("demo.ts", TYPESCRIPT_REMOVAL_VERB_LITERAL, as_text=True).obfuscated_leads

        self.assertEqual(leads, [])


class TriagedTypeScriptLiteral(unittest.TestCase):
    def test_skillspector_reads_each_triaged_typescript_literal_as_obfuscated_text(self):
        for path, literal in TRIAGED_TYPESCRIPT_LITERALS.items():
            with self.subTest(path):
                reasons = skip_reasons(path, literal + EIGHT_KILOBYTES_OF_TYPESCRIPT)

                self.assertIn(
                    (path, "obfuscated_instruction_text"),
                    reasons,
                    fixed_at_the_source("test_each_triaged_typescript_literal_s_skip_matches_its_triage_record", f"the {path} entry in TRIAGED_TYPESCRIPT_LITERALS and its reviewed_skips record in triage-records.json"),
                )

    def test_each_triaged_typescript_literal_s_skip_matches_its_triage_record(self):
        records = json.loads(vetting.RECORDS.read_text())
        for path, literal in TRIAGED_TYPESCRIPT_LITERALS.items():
            with self.subTest(path):
                untriaged = vetting.unrecorded_skips(skips(path, literal + EIGHT_KILOBYTES_OF_TYPESCRIPT), records, "cursor/plugins", "pstack")

                self.assertEqual(untriaged, [])


if __name__ == "__main__":
    unittest.main()
