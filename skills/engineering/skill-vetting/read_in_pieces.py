"""Reads a file SkillSpector skipped at its parse limit, by cutting it at each reported span start and scanning the pieces fresh.

read_in_pieces.py FILE --tree TREE [--as-text]"""
import pathlib
from typing import NamedTuple

import vetting


class Finding(NamedTuple):
    rule: str
    line: int
    severity: str
    evidence: str


class PieceScan(NamedTuple):
    parse_limits: list
    findings: list


class UnreadLine(NamedTuple):
    number: int
    text: str


class Reading(NamedTuple):
    new_findings: list
    unread_lines: list


def line_number(text, offset):
    return text.count("\n", 0, offset) + 1


def after_line(text, start, end):
    """What is left of a piece once the line it starts on is set aside."""
    line_end = text.find("\n", start, end)
    return [(line_end + 1, end)] if line_end != -1 and line_end + 1 < end else []


def between_cuts(start, end, limits):
    cuts = [start, *sorted({start + limit for limit in limits}), end]
    return list(zip(cuts, cuts[1:]))


def read(name, text, scanner):
    """Each piece is cut at its parse limits until every piece reads completely; a limit at a piece's first character sets its line aside."""
    whole = scanner(name, text)
    lines = text.split("\n")
    pieces = [(0, len(text), whole)]
    findings = {}
    unread = set()
    while pieces:
        start, end, scan = pieces.pop()
        first_line = line_number(text, start)
        findings |= {(finding.rule, finding.line + first_line - 1): finding._replace(line=finding.line + first_line - 1) for finding in scan.findings}
        if 0 in scan.parse_limits:
            unread.add(UnreadLine(first_line, lines[first_line - 1]))
            following = after_line(text, start, end)
        else:
            following = between_cuts(start, end, scan.parse_limits) if scan.parse_limits else []
        pieces += [(piece_start, piece_end, scanner(name, text[piece_start:piece_end])) for piece_start, piece_end in following]
    known = {(finding.rule, finding.line) for finding in whole.findings}
    new = [finding for key, finding in findings.items() if key not in known]
    return Reading(sorted(new, key=lambda finding: (finding.line, finding.rule)), sorted(unread))


def piece_name(path, as_text):
    """Cutting JavaScript or TypeScript breaks its parse, so those pieces are read as text."""
    name = pathlib.PurePath(path).name
    return f"{name}.txt" if as_text else name


def piece_scan(report):
    """SkillSpector's report on one piece: where each span its parser could not close starts, and what it found."""
    limits = [skip["parser_diagnostic"]["source_start_offset"] for skip in vetting.skipped_files(report) if skip["reason_code"] == "static_parse_limit"]
    findings = [Finding(issue["id"], issue["location"]["start_line"], issue["severity"], issue["finding"]) for issue in report["issues"]]
    return PieceScan(limits, findings)
