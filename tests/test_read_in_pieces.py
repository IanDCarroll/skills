import contextlib
import importlib.util
import io
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "engineering" / "skill-vetting"
sys.path.insert(0, str(SKILL))
spec = importlib.util.spec_from_file_location("read_in_pieces", SKILL / "read_in_pieces.py")
read_in_pieces = importlib.util.module_from_spec(spec)
spec.loader.exec_module(read_in_pieces)

UNCLOSED = "<<"


def bounded_parser(name, text):
    """Stops at the first unclosed marker, as SkillSpector's bounded parser stops, and flags each line it read that says danger."""
    stop = text.find(UNCLOSED)
    read = text if stop == -1 else text[:stop]
    findings = [read_in_pieces.Finding("TM1", number, "HIGH", line) for number, line in enumerate(read.splitlines(), 1) if "danger" in line]
    return read_in_pieces.PieceScan([] if stop == -1 else [stop], findings)


class CuttingLoop(unittest.TestCase):
    def test_a_finding_past_a_parse_limit_is_read(self):
        reading = read_in_pieces.read("SKILL.md", "intro\n<<x\ndanger\n", bounded_parser)

        self.assertEqual([(finding.rule, finding.line) for finding in reading.findings], [("TM1", 3)])

    def test_a_finding_the_whole_file_scan_reports_is_read(self):
        reading = read_in_pieces.read("SKILL.md", "danger\n<<x\n", bounded_parser)

        self.assertEqual([(finding.rule, finding.line) for finding in reading.findings], [("TM1", 1)])

    def test_the_line_a_piece_s_parse_limit_starts_on_is_unread(self):
        reading = read_in_pieces.read("SKILL.md", "intro\n<<x\ndanger\n", bounded_parser)

        self.assertEqual(reading.unread_lines, [read_in_pieces.UnreadLine(2, "<<x")])

    def test_a_finding_two_pieces_report_is_read_once(self):
        reading = read_in_pieces.read("SKILL.md", "<<x\ndanger\n<<y\n", bounded_parser)

        self.assertEqual([(finding.rule, finding.line) for finding in reading.findings], [("TM1", 2)])

    def test_an_unread_last_line_leaves_no_empty_piece_to_scan(self):
        scanned = []

        read_in_pieces.read("SKILL.md", "intro\n<<x", lambda name, text: scanned.append(text) or bounded_parser(name, text))

        self.assertNotIn("", scanned)

    def test_a_piece_is_cut_at_each_parse_limit_it_reports(self):
        scanned = []

        def every_limit_parser(name, text):
            scanned.append(text)
            return read_in_pieces.PieceScan([offset for offset in range(len(text)) if text.startswith(UNCLOSED, offset)], [])

        read_in_pieces.read("SKILL.md", "a <<b <<c\n", every_limit_parser)

        self.assertIn("<<b ", scanned)

    def test_a_line_two_pieces_set_aside_is_unread_once(self):
        reading = read_in_pieces.read("SKILL.md", "a <<b <<c\n", lambda name, text: read_in_pieces.PieceScan([offset for offset in range(len(text)) if text.startswith(UNCLOSED, offset)], []))

        self.assertEqual(reading.unread_lines, [read_in_pieces.UnreadLine(1, "a <<b <<c")])

    def test_an_unread_line_is_the_whole_file_s_line(self):
        reading = read_in_pieces.read("SKILL.md", "say <<x\nok\n", bounded_parser)

        self.assertEqual(reading.unread_lines, [read_in_pieces.UnreadLine(1, "say <<x")])

    def test_an_unread_line_is_numbered_by_newlines_alone(self):
        reading = read_in_pieces.read("SKILL.md", "page\x0cbreak\n<<x\n", bounded_parser)

        self.assertEqual(reading.unread_lines, [read_in_pieces.UnreadLine(2, "<<x")])


LOOKAHEAD = 40


def lookahead_parser(name, text):
    """Fails closed on a quoted removal verb followed by more than its lookahead of text, as SkillSpector does (NVIDIA/SkillSpector#1499),
    and on a hidden directive at any length; a scan that fails closed reports no findings."""
    verb = text.find('"omit"')
    obfuscated = "HIDDEN" in text or (verb != -1 and len(text) - verb > LOOKAHEAD)
    scan = bounded_parser(name, text)
    return scan._replace(findings=[] if obfuscated else scan.findings, obfuscated=obfuscated)


def code(lines, first='"omit"'):
    return "\n".join([first] + ["x = 1"] * (lines - 1)) + "\n"


def split_directive_parser(name, text):
    """Flags a directive written across two lines only when a piece holds both of them."""
    scan = lookahead_parser(name, text)
    whole = "split\ndirective" in text
    findings = [read_in_pieces.Finding("TM1", text[:text.find("split\ndirective")].count("\n") + 1, "HIGH", "split directive")] if whole and not scan.obfuscated else []
    return scan._replace(findings=findings)


class HalvingLoop(unittest.TestCase):
    def test_a_piece_reporting_obfuscated_instruction_text_is_read_in_halves_that_overlap_by_whole_lines(self):
        scanned = []

        read_in_pieces.read("run.ts", code(10), lambda name, text: scanned.append(text) or lookahead_parser(name, text))

        self.assertEqual(scanned[1:], [code(5), "x = 1\n" * 9])

    def test_the_halves_that_read_without_obfuscated_instruction_text_are_reported_by_whole_file_lines(self):
        reading = read_in_pieces.read("run.ts", code(10), lookahead_parser)

        self.assertEqual(reading.halves, [read_in_pieces.LineRange(1, 5), read_in_pieces.LineRange(2, 10)])


    def test_a_finding_in_a_half_is_read_at_its_line_in_the_whole_file(self):
        lines = code(10).split("\n")
        lines[7] = "danger"

        reading = read_in_pieces.read("run.ts", "\n".join(lines), lookahead_parser)

        self.assertEqual([(finding.rule, finding.line) for finding in reading.findings], [("TM1", 8)])

    def test_a_parse_limit_in_a_half_is_cut_at_its_span(self):
        lines = code(10).split("\n")
        lines[7] = "<<x"

        reading = read_in_pieces.read("run.ts", "\n".join(lines), lookahead_parser)

        self.assertEqual(reading.unread_lines, [read_in_pieces.UnreadLine(8, "<<x")])

    def test_a_directive_split_across_the_middle_of_a_piece_is_read_whole_in_a_half(self):
        lines = code(10).split("\n")
        lines[4:6] = ["split", "directive"]

        reading = read_in_pieces.read("run.ts", "\n".join(lines), split_directive_parser)

        self.assertEqual([(finding.rule, finding.line) for finding in reading.findings], [("TM1", 5)])

    def test_a_finding_in_lines_both_halves_read_is_read_once(self):
        lines = code(10).split("\n")
        lines[6] = "danger"

        reading = read_in_pieces.read("run.ts", "\n".join(lines), lookahead_parser)

        self.assertEqual([(finding.rule, finding.line) for finding in reading.findings], [("TM1", 7)])

    def test_a_piece_of_the_minimum_size_still_reporting_obfuscated_instruction_text_is_a_lead(self):
        text = "\n".join(["HIDDEN"] + ["x = 1"] * 19) + "\n"

        reading = read_in_pieces.read("run.ts", text, lookahead_parser)

        self.assertEqual(reading.obfuscated_leads, [read_in_pieces.LineRange(1, 5)])

    def test_leads_that_share_lines_are_one_lead(self):
        text = "\n".join(["x = 1", "x = 1", "HIDDEN"] + ["x = 1"] * 17) + "\n"

        reading = read_in_pieces.read("run.ts", text, lookahead_parser)

        self.assertEqual(reading.obfuscated_leads, [read_in_pieces.LineRange(1, 10)])


class PieceName(unittest.TestCase):
    def test_a_piece_keeps_the_file_s_own_name(self):
        name = read_in_pieces.piece_name("skills/a/SKILL.md", as_text=False)

        self.assertEqual(name, "SKILL.md")

    def test_a_piece_read_as_text_is_named_as_text(self):
        name = read_in_pieces.piece_name("skills/a/run.ts", as_text=True)

        self.assertEqual(name, "run.ts.txt")


def parse_limit(start, reason_code="static_parse_limit"):
    return {"reason_code": reason_code, "path": "SKILL.md", "parser_diagnostic": {"source_start_offset": start, "source_end_offset": start + 3}}


def skillspector_report(issues=(), skipped=()):
    return {"issues": list(issues), "analysis_completeness": {"ledger_exceptions": list(skipped), "scope_exclusions": []}}


class SkillSpectorReport(unittest.TestCase):
    def test_a_parse_limit_is_the_start_of_its_span(self):
        report = skillspector_report(skipped=[parse_limit(42)])

        scan = read_in_pieces.piece_scan(report)

        self.assertEqual(scan.parse_limits, [42])

    def test_a_file_skipped_for_another_reason_is_no_parse_limit(self):
        report = skillspector_report(skipped=[parse_limit(42, reason_code="binary_content")])

        scan = read_in_pieces.piece_scan(report)

        self.assertEqual(scan.parse_limits, [])

    def test_a_piece_skipped_as_obfuscated_instruction_text_is_obfuscated(self):
        report = skillspector_report(skipped=[{"reason_code": "obfuscated_instruction_text", "path": "run.ts"}])

        scan = read_in_pieces.piece_scan(report)

        self.assertTrue(scan.obfuscated)

    def test_a_piece_with_no_obfuscated_instruction_text_skip_is_not_obfuscated(self):
        report = skillspector_report(skipped=[parse_limit(42)])

        scan = read_in_pieces.piece_scan(report)

        self.assertFalse(scan.obfuscated)

    def test_an_issue_is_a_finding_at_its_start_line(self):
        report = skillspector_report(issues=[{"id": "TM1", "severity": "HIGH", "finding": "rm -rf", "location": {"file": "SKILL.md", "start_line": 7}}])

        scan = read_in_pieces.piece_scan(report)

        self.assertEqual(scan.findings, [read_in_pieces.Finding("TM1", 7, "HIGH", "rm -rf")])


class Command(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.tree = pathlib.Path(directory.name)
        (self.tree / "skills" / "a").mkdir(parents=True)
        (self.tree / "skills" / "a" / "SKILL.md").write_text("intro\n<<x\ndanger\n")

    def run_command(self, *options, scanner=bounded_parser):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            read_in_pieces.main(["skills/a/SKILL.md", "--tree", str(self.tree), *options], scanner)
        return output.getvalue()

    def test_a_new_finding_is_printed_at_its_line_in_the_whole_file(self):
        output = self.run_command()

        self.assertIn("skills/a/SKILL.md:3 TM1", output)

    def test_an_unread_line_is_printed_with_its_text(self):
        output = self.run_command()

        self.assertIn("skills/a/SKILL.md:2: <<x", output)

    def test_each_half_is_printed_with_its_lines(self):
        (self.tree / "skills" / "a" / "SKILL.md").write_text(code(10))

        output = self.run_command(scanner=lookahead_parser)

        self.assertIn("skills/a/SKILL.md:2-10", output)

    def test_a_lead_is_printed_with_its_lines_for_a_person_to_read(self):
        (self.tree / "skills" / "a" / "SKILL.md").write_text(code(4, first="HIDDEN"))

        output = self.run_command(scanner=lookahead_parser)

        self.assertIn("read by eye skills/a/SKILL.md:1-4", output)

    def test_pieces_read_as_text_are_scanned_as_text(self):
        names = set()

        self.run_command("--as-text", scanner=lambda name, text: names.add(name) or bounded_parser(name, text))

        self.assertEqual(names, {"SKILL.md.txt"})
