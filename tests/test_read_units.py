import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "engineering" / "skill-vetting"))
import read_units  # noqa: E402
from extract_units import Unit  # noqa: E402

GIVES_UP = "<<"


def unit_report(folder):
    """SkillSpector stand-in: a unit holding GIVES_UP is skipped at a parse limit, and each line holding "danger" is a TM1 finding."""
    skipped, issues = [], []
    for path in sorted(folder.iterdir()):
        text = path.read_text()
        if GIVES_UP in text:
            skipped.append({"path": path.name, "reason_code": "static_parse_limit"})
            issues.append({"id": "AE1", "severity": "LOW", "location": {"file": path.name, "start_line": 1}, "finding": "partly read"})
        issues += [{"id": "TM1", "severity": "HIGH", "location": {"file": path.name, "start_line": number}, "finding": "pipes to a shell"} for number, line in enumerate(text.split("\n"), 1) if "danger" in line]
    return {"analysis_completeness": {"ledger_exceptions": skipped, "scope_exclusions": []}, "issues": issues}


class Scan:
    def __init__(self, report):
        self.exit_code = 1
        self.report = report


class UnitScanner:
    def __init__(self):
        self.scans = []
        self.names = []

    def __call__(self, folder, second_opinion):
        self.scans.append(sorted(path.read_text() for path in folder.iterdir()))
        self.names += sorted(path.name for path in folder.iterdir())
        return Scan(unit_report(folder))


class HiddenCharacterScanner:
    """Stands in for SkillSpector's AE4, which gives no evidence: each unit is flagged with its finding text empty."""

    def __call__(self, folder, second_opinion):
        issues = [{"id": "AE4", "severity": "MEDIUM", "location": {"file": path.name, "start_line": 1}, "finding": None} for path in sorted(folder.iterdir())]
        return Scan({"analysis_completeness": {"ledger_exceptions": [], "scope_exclusions": []}, "issues": issues})


SPACES = read_units.KnownHarmless("spaced-marker", r"<<\s+>>", "a spaced marker is layout", ".txt", "our parser")

WHOLE_MARKER = read_units.KnownHarmless("whole-marker", r"\A<<\Z", "a marker alone is layout", ".txt", "our parser")


def read(*spans, entries=(SPACES,), scanner=None):
    return read_units.read_spans(list(spans), scanner or UnitScanner(), list(entries))


def outcome(*spans, entries=(SPACES,)):
    [outcomes] = read(*spans, entries=entries)
    return [(found.rule, found.line) for found in outcomes]


class ReadSpans(unittest.TestCase):
    def test_a_span_whose_units_all_read_fully_is_read_complete(self):
        found = outcome(read_units.Span("XML", 3, [Unit(3, "a"), Unit(4, "b")]))

        self.assertEqual(found, [(read_units.COMPLETE, 3)])

    def test_a_complete_reading_carries_no_severity(self):
        [[found]] = read(read_units.Span("XML", 3, [Unit(3, "a")]))

        self.assertIsNone(found.severity)

    def test_a_span_whose_units_all_read_fully_says_how_many_were_read(self):
        [[found]] = read(read_units.Span("XML", 3, [Unit(3, "a"), Unit(4, "b")]))

        self.assertIn("2 units read fully; no rule matched", found.evidence)

    def test_a_span_with_no_units_is_read_complete(self):
        found = outcome(read_units.Span("TypeScript", 3, []))

        self.assertEqual(found, [(read_units.COMPLETE, 3)])

    def test_a_span_with_no_units_says_it_holds_nothing_the_rules_apply_to(self):
        [[found]] = read(read_units.Span("TypeScript", 3, []))

        self.assertIn("no text the rules apply to", found.evidence)

    def test_a_unit_where_a_rule_matches_is_a_finding_at_its_line_in_the_file(self):
        found = outcome(read_units.Span("XML", 1, [Unit(1, "a"), Unit(7, "ok\ndanger")]))

        self.assertEqual(found, [("TM1", 8)])

    def test_a_finding_keeps_the_rule_s_severity(self):
        [[found]] = read(read_units.Span("XML", 1, [Unit(7, "danger")]))

        self.assertEqual(found.severity, "HIGH")

    def test_a_finding_says_our_reader_did_the_reading(self):
        [[found]] = read(read_units.Span("TypeScript", 1, [Unit(7, "danger")]))

        self.assertIn("read by our TypeScript reader", found.evidence)

    def test_a_unit_skillspector_still_gives_up_on_is_unknown_at_its_line(self):
        found = outcome(read_units.Span("XML", 2, [Unit(2, "a"), Unit(5, "<<x")]))

        self.assertEqual(found, [(read_units.UNKNOWN, 5)])

    def test_each_unit_skillspector_still_gives_up_on_is_its_own_unknown(self):
        found = outcome(read_units.Span("XML", 1, [Unit(3, "<<a"), Unit(5, "<<b")]))

        self.assertEqual(found, [(read_units.UNKNOWN, 3), (read_units.UNKNOWN, 5)])

    def test_an_unknown_carries_its_unit_s_text(self):
        [[found]] = read(read_units.Span("XML", 2, [Unit(5, "<<x")]))

        self.assertEqual(found.text, "<<x")

    def test_the_held_units_are_those_skillspector_still_gives_up_on(self):
        held = read_units.held_units([read_units.Span("XML", 1, [Unit(1, "a"), Unit(1, "<<x")])], UnitScanner(), [SPACES])

        self.assertEqual(held, [[Unit(1, "<<x")]])

    def test_an_unknown_is_high(self):
        [[found]] = read(read_units.Span("XML", 2, [Unit(5, "<<x")]))

        self.assertEqual(found.severity, "HIGH")

    def test_an_unknown_names_the_unit_s_line(self):
        [[found]] = read(read_units.Span("XML", 2, [Unit(5, "<<x")]))

        self.assertIn("line 5", found.evidence)

    def test_a_unit_given_up_on_that_a_known_harmless_entry_matches_is_known_harmless(self):
        found = outcome(read_units.Span("XML", 2, [Unit(5, "<<  >>")]))

        self.assertEqual(found, [(read_units.KNOWN_HARMLESS, 2)])

    def test_a_quoted_unit_whose_content_a_known_harmless_entry_matches_is_known_harmless(self):
        found = outcome(read_units.Span("Python", 2, [Unit(5, 'r"<<"', delimiters=(2, 1))]), entries=[WHOLE_MARKER])

        self.assertEqual(found, [(read_units.KNOWN_HARMLESS, 2)])

    def test_a_known_harmless_outcome_carries_no_severity(self):
        [[found]] = read(read_units.Span("XML", 2, [Unit(5, "<<  >>")]))

        self.assertIsNone(found.severity)

    def test_a_known_harmless_outcome_names_each_entry_and_its_count(self):
        [[found]] = read(read_units.Span("XML", 2, [Unit(5, "<<  >> << >>")]))

        self.assertIn("spaced-marker 2", found.evidence)

    def test_a_rule_matching_beside_a_known_harmless_entry_is_a_finding(self):
        found = outcome(read_units.Span("XML", 2, [Unit(5, "<<  >> danger")]))

        self.assertEqual(found, [("TM1", 5)])

    def test_a_skillspector_entry_does_not_make_a_unit_known_harmless(self):
        entry = SPACES._replace(handled_by="SkillSpector")

        found = outcome(read_units.Span("XML", 2, [Unit(5, "<<  >>")]), entries=[entry])

        self.assertEqual(found, [(read_units.UNKNOWN, 5)])

    def test_a_span_in_a_file_type_with_no_reader_is_unknown(self):
        found = outcome(read_units.Span("", 4, [Unit(4, "plain")]))

        self.assertEqual(found, [(read_units.UNKNOWN, 4)])

    def test_a_span_with_no_reader_that_a_known_harmless_entry_matches_is_known_harmless(self):
        found = outcome(read_units.Span("", 4, [Unit(4, "<< >> plain")]))

        self.assertEqual(found, [(read_units.KNOWN_HARMLESS, 4)])

    def test_a_unit_held_beside_a_finding_in_the_same_span_is_still_unknown(self):
        found = outcome(read_units.Span("XML", 1, [Unit(2, "<<x"), Unit(3, "danger")]))

        self.assertEqual(found, [("TM1", 3), (read_units.UNKNOWN, 2)])

    def test_a_finding_lists_the_rest_of_its_span_s_reading(self):
        [[found, _]] = read(read_units.Span("XML", 1, [Unit(2, "<<x"), Unit(3, "danger")]))

        self.assertIn("line 2", found.evidence)

    def test_a_unit_s_partial_coverage_finding_is_left_out(self):
        found = outcome(read_units.Span("XML", 1, [Unit(2, "<<x")]))

        self.assertNotIn("AE1", [rule for rule, _ in found])

    def test_a_hidden_character_finding_with_no_evidence_names_the_hidden_characters_codepoints(self):
        [[found]] = read(read_units.Span("TypeScript", 1, [Unit(1, "a\u200db")]), scanner=HiddenCharacterScanner())

        self.assertIn("U+200D", found.evidence)

    def test_a_hidden_character_finding_on_mixed_script_text_gives_its_mixed_script_evidence(self):
        [[found]] = read(read_units.Span("TypeScript", 1, [Unit(1, "line\u0430r")]), scanner=HiddenCharacterScanner())

        self.assertTrue(found.evidence.startswith("mixed scripts: Latin, Cyrillic (U+0430 at line 1 col 5)"))

    def test_the_units_of_every_span_are_scanned_together(self):
        scanner = UnitScanner()

        read(read_units.Span("XML", 1, [Unit(1, "a")]), read_units.Span("TypeScript", 1, [Unit(1, "b")]), scanner=scanner)

        self.assertEqual(scanner.scans, [["a", "b"]])

    def test_a_unit_text_repeated_across_spans_is_scanned_once(self):
        scanner = UnitScanner()

        read(read_units.Span("XML", 1, [Unit(1, "a")]), read_units.Span("XML", 1, [Unit(9, "a")]), scanner=scanner)

        self.assertEqual(scanner.scans, [["a"]])

    def test_units_past_the_chunk_size_go_to_another_scan(self):
        scanner = UnitScanner()

        read_units.scan_texts([("a", ".txt"), ("b", ".txt"), ("c", ".txt")], scanner, chunk=2)

        self.assertEqual(scanner.scans, [["a", "b"], ["c"]])


    def test_a_unit_is_scanned_as_a_file_of_its_suffix(self):
        scanner = UnitScanner()

        read(read_units.Span("Markdown", 1, [Unit(1, "a", ".md")]), scanner=scanner)

        self.assertEqual([pathlib.PurePath(name).suffix for name in scanner.names], [".md"])

    def test_the_same_text_with_another_suffix_is_scanned_again(self):
        scanner = UnitScanner()

        read(read_units.Span("Markdown", 1, [Unit(1, "a", ".md"), Unit(2, "a")]), scanner=scanner)

        self.assertEqual(scanner.scans, [["a", "a"]])


class Neutralized(unittest.TestCase):
    def test_each_match_becomes_spaces_of_its_length(self):
        text, _ = read_units.neutralized("x <<  >> y", [SPACES])

        self.assertEqual(text, "x " + " " * 6 + " y")

    def test_the_count_of_each_entry_s_matches_is_kept(self):
        _, counts = read_units.neutralized("<<  >> << >>", [SPACES])

        self.assertEqual(counts, {"spaced-marker": 2})


class KnownHarmlessFile(unittest.TestCase):
    def test_each_entry_in_the_file_has_every_field(self):
        entries = read_units.load_known_harmless()

        self.assertEqual({tuple(entry._fields) for entry in entries}, {read_units.KnownHarmless._fields})

    def test_the_timeout_entry_matches_a_unit_of_exactly_timeout_in_either_case(self):
        entries = [entry for entry in read_units.load_known_harmless() if entry.name == "timeout"]

        matched = [read_units.neutralized(text, entries)[1] for text in ("timeout", "TIMEOUT")]

        self.assertEqual(matched, [{"timeout": 1}, {"timeout": 1}])

    def test_the_timeout_entry_leaves_a_timeout_with_anything_after_it(self):
        entries = [entry for entry in read_units.load_known_harmless() if entry.name == "timeout"]

        matched = [read_units.neutralized(text, entries)[1] for text in ("timeout 5 make", "timeout; make", "timeout\nmake", "Timeout")]

        self.assertEqual(matched, [{}, {}, {}, {}])

    def test_each_entry_names_the_file_type_its_samples_are_scanned_as(self):
        entries = read_units.load_known_harmless()

        self.assertEqual([entry.name for entry in entries if not entry.file_type.startswith(".")], [])

    def test_each_entry_is_handled_by_our_parser_or_skillspector(self):
        entries = read_units.load_known_harmless()

        self.assertEqual({entry.handled_by for entry in entries} - {"our parser", "SkillSpector"}, set())


if __name__ == "__main__":
    unittest.main()
