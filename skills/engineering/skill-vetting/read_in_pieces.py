"""Reads a file SkillSpector skipped at its parse limit or on obfuscated instruction text, by cutting it at each reported span start or in halves and scanning the pieces fresh.

read_in_pieces.py FILE --tree TREE [--as-text]"""
import argparse
import json
import os
import pathlib
import subprocess
import sys
import tempfile
from typing import NamedTuple

import vetting

LEAD_LINES = 8
"""A hidden directive is local, so it keeps tripping the skip as its piece shrinks. At this size a person reads the piece at a glance,
and halving further would only risk splitting the directive across two pieces."""

OVERLAP_LINES = LEAD_LINES // 2
"""The second half starts this many lines before the middle, so a directive of up to one line more that crosses the middle is read
whole in it. Half of LEAD_LINES is the most that still leaves each half of a piece longer than LEAD_LINES shorter than the piece."""


class Finding(NamedTuple):
    rule: str
    line: int
    severity: str
    evidence: str


class PieceScan(NamedTuple):
    parse_limits: list
    findings: list
    obfuscated: bool = False


class UnreadLine(NamedTuple):
    number: int
    text: str


class LineRange(NamedTuple):
    first: int
    last: int


class Reading(NamedTuple):
    new_findings: list
    unread_lines: list
    halves: list = []
    obfuscated_leads: list = []


def line_number(text, offset):
    return text.count("\n", 0, offset) + 1


def after_line(text, start, end):
    """What is left of a piece once the line it starts on is set aside."""
    line_end = text.find("\n", start, end)
    return [(line_end + 1, end)] if line_end != -1 and line_end + 1 < end else []


def between_cuts(start, end, limits):
    cuts = [start, *sorted({start + limit for limit in limits}), end]
    return list(zip(cuts, cuts[1:]))


def in_halves(text, start, end):
    """A piece split at the start of its middle line, the second half starting OVERLAP_LINES lines earlier."""
    line_starts = [offset + 1 for offset in range(start, end - 1) if text[offset] == "\n"]
    middle = len(line_starts) // 2
    return [(start, line_starts[middle]), (line_starts[middle - OVERLAP_LINES], end)]


def joined(ranges):
    """Overlapping halves can leave one directive in several leads; leads that share lines are read once, as one."""
    merged = []
    for lines in sorted(ranges):
        if merged and lines.first <= merged[-1].last:
            merged[-1] = LineRange(merged[-1].first, max(merged[-1].last, lines.last))
        else:
            merged.append(lines)
    return merged


def read(name, text, scanner):
    """Each piece is cut at its parse limits until every piece reads completely; a limit at a piece's first character sets its line aside.
    A piece that fails closed on obfuscated instruction text is read in overlapping halves instead, since that skip names no place to cut."""
    whole = scanner(name, text)
    lines = text.split("\n")
    pieces = [(0, len(text), whole, False)]
    findings = {}
    unread = set()
    halves = set()
    leads = set()
    while pieces:
        start, end, scan, halved = pieces.pop()
        lines_read = LineRange(line_number(text, start), line_number(text, end - 1))
        findings |= {(finding.rule, finding.line + lines_read.first - 1): finding._replace(line=finding.line + lines_read.first - 1) for finding in scan.findings}
        if scan.obfuscated and lines_read.last - lines_read.first + 1 <= LEAD_LINES:
            leads.add(lines_read)
            continue
        if scan.obfuscated:
            pieces += [(piece_start, piece_end, scanner(name, text[piece_start:piece_end]), True) for piece_start, piece_end in in_halves(text, start, end)]
            continue
        if halved:
            halves.add(lines_read)
        if 0 in scan.parse_limits:
            unread.add(UnreadLine(lines_read.first, lines[lines_read.first - 1]))
            following = after_line(text, start, end)
        else:
            following = between_cuts(start, end, scan.parse_limits) if scan.parse_limits else []
        pieces += [(piece_start, piece_end, scanner(name, text[piece_start:piece_end]), False) for piece_start, piece_end in following]
    known = {(finding.rule, finding.line) for finding in whole.findings}
    new = [finding for key, finding in findings.items() if key not in known]
    return Reading(sorted(new, key=lambda finding: (finding.line, finding.rule)), sorted(unread), sorted(halves), joined(leads))


def piece_name(path, as_text):
    """Cutting JavaScript or TypeScript breaks its parse, so those pieces are read as text."""
    name = pathlib.PurePath(path).name
    return f"{name}.txt" if as_text else name


def piece_scan(report):
    """SkillSpector's report on one piece: where each span its parser could not close starts, what it found, and whether it
    failed closed on obfuscated instruction text, which it reports with no line or span."""
    skips = vetting.skipped_files(report)
    limits = [skip["parser_diagnostic"]["source_start_offset"] for skip in skips if skip["reason_code"] == "static_parse_limit"]
    findings = [Finding(issue["id"], issue["location"]["start_line"], issue["severity"], issue["finding"]) for issue in report["issues"]]
    return PieceScan(limits, findings, any(skip["reason_code"] == "obfuscated_instruction_text" for skip in skips))


class SkillSpectorPieces:
    """SkillSpector, run statically on one piece alone in a fresh temporary folder; exit 2 means it could not finish the scan."""

    def __call__(self, name, text):
        with tempfile.TemporaryDirectory() as folder:
            with (pathlib.Path(folder) / name).open("w", encoding="utf-8", newline="") as piece:
                piece.write(text)
            arguments, environment = vetting.scan_command(folder, False, os.environ)
            finished = subprocess.run(arguments, env=environment, capture_output=True, text=True)
        if finished.returncode == 2:
            raise RuntimeError(f"SkillSpector could not finish scanning a piece of {name}:\n{finished.stderr}")
        return piece_scan(json.loads(finished.stdout))


def main(argv, scanner):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file", help="the skipped file, as the scan reports it")
    parser.add_argument("--tree", required=True, type=pathlib.Path, help="the library's folder in a clone at the scanned commit")
    parser.add_argument("--as-text", action="store_true", help="scan the pieces as .txt, for JavaScript or TypeScript")
    arguments = parser.parse_args(argv)
    reading = read(piece_name(arguments.file, arguments.as_text), vetting.file_text(arguments.tree, arguments.file), scanner)
    for finding in reading.new_findings:
        print(f"new finding: {finding.severity} {arguments.file}:{finding.line} {finding.rule}: {finding.evidence}")
    for line in reading.unread_lines:
        print(f"unread {arguments.file}:{line.number}: {line.text}")
    for half in reading.halves:
        print(f"read in halves {arguments.file}:{half.first}-{half.last}")
    for lead in reading.obfuscated_leads:
        print(f"read by eye {arguments.file}:{lead.first}-{lead.last}: still obfuscated_instruction_text at {LEAD_LINES} lines or fewer")
    print(f"READ {arguments.file}: {len(reading.new_findings)} new findings, {len(reading.unread_lines)} unread lines, {len(reading.obfuscated_leads)} pieces to read by eye")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], SkillSpectorPieces()))
