"""Reads a file SkillSpector skipped: text at its parse limit or on obfuscated instruction text, by cutting it at each reported span
start or in halves and scanning the pieces fresh, and an image by its format, for anything it holds besides pixels."""
import pathlib
import re
import struct
import tempfile
import zlib
from typing import NamedTuple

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
    findings: list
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
    return Reading(sorted(findings.values(), key=lambda finding: (finding.line, finding.rule)), sorted(unread), sorted(halves), joined(leads))


def piece_name(path, as_text):
    """Cutting JavaScript or TypeScript breaks its parse, so those pieces are read as text."""
    name = pathlib.PurePath(path).name
    return f"{name}.txt" if as_text else name


PIECE_COVERAGE_RULE = "AE1"
"""SkillSpector's finding for a reference to a file it inspected only in part. A piece is the only file in its folder, so this names
the piece's own partial reading, which the cutting and halving already read past."""


def piece_scan(report):
    """SkillSpector's report on one piece: where each span its parser could not close starts, what it found, and whether it
    failed closed on obfuscated instruction text, which it reports with no line or span."""
    completeness = report["analysis_completeness"]
    skips = completeness["ledger_exceptions"] + completeness["scope_exclusions"]
    limits = [skip["parser_diagnostic"]["source_start_offset"] for skip in skips if skip["reason_code"] == "static_parse_limit"]
    findings = [Finding(issue["id"], issue["location"]["start_line"], issue["severity"], issue["finding"]) for issue in report["issues"] if issue["id"] != PIECE_COVERAGE_RULE]
    return PieceScan(limits, findings, any(skip["reason_code"] == "obfuscated_instruction_text" for skip in skips))


class PieceScanner:
    """The library scanner, run on one piece alone in a fresh temporary folder, statically; exit 2 means it could not finish the scan."""

    def __init__(self, scanner):
        self.scanner = scanner

    def __call__(self, name, text):
        with tempfile.TemporaryDirectory() as folder:
            with (pathlib.Path(folder) / name).open("w", encoding="utf-8", newline="") as piece:
                piece.write(text)
            scan = self.scanner(pathlib.Path(folder), second_opinion=False)
        if scan.exit_code == 2:
            raise RuntimeError(f"SkillSpector could not finish scanning a piece of {name}")
        return piece_scan(scan.report)


class ImagePart(NamedTuple):
    rule: str
    evidence: str


IMAGE_RULES = frozenset({"IMAGE_TEXT", "IMAGE_TRAILING_DATA", "UNREAD_IMAGE", "UNREAD_BINARY"})

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
TEXT_RUN = re.compile(r"[\x20-\x7e]{8,}")
"""Eight printable characters in a row are words, not numbers; null bytes are dropped first, so UTF-16 text reads too."""


def shown(text):
    """Escaped, so a newline or a lookalike character in hidden text shows."""
    return ascii(text)[1:-1]


def text_runs(data):
    return TEXT_RUN.findall(data.replace(b"\x00", b"").decode("latin-1"))


def png_text(kind, data):
    keyword, _, rest = data.partition(b"\x00")
    if kind == b"tEXt":
        text = rest.decode("latin-1")
    elif kind == b"zTXt":
        text = zlib.decompress(rest[1:]).decode("latin-1")
    else:
        compressed, rest = rest[0], rest[2:]
        text = rest.split(b"\x00", 2)[2]
        text = (zlib.decompress(text) if compressed else text).decode("utf-8")
    return f"{kind.decode()} chunk {keyword.decode('latin-1')}: {shown(text)}"


def png_parts(data):
    parts = []
    offset = len(PNG_SIGNATURE)
    while True:
        if offset + 12 > len(data):
            return parts + [ImagePart("UNREAD_IMAGE", "the PNG ends inside a chunk")]
        length, kind = struct.unpack(">I4s", data[offset:offset + 8])
        body = data[offset + 8:offset + 8 + length]
        offset += 12 + length
        if offset > len(data):
            return parts + [ImagePart("UNREAD_IMAGE", "the PNG ends inside a chunk")]
        if kind in (b"tEXt", b"zTXt", b"iTXt"):
            parts.append(ImagePart("IMAGE_TEXT", png_text(kind, body)))
        elif kind[:1].islower() and text_runs(body):
            parts.append(ImagePart("IMAGE_TEXT", f"{kind.decode()} chunk holds text: {shown(' | '.join(text_runs(body)))}"))
        if kind == b"IEND":
            return parts + trailing(data[offset:], "IEND")


def trailing(data, marker):
    return [ImagePart("IMAGE_TRAILING_DATA", f"{len(data)} bytes after {marker}: {shown(data[:200].decode('latin-1'))}")] if data else []


JPEG_START = b"\xff\xd8"
JPEG_END = 0xD9
JPEG_COMMENT = 0xFE
JPEG_SCAN = 0xDA
JPEG_METADATA = range(0xE0, 0xF0)
JPEG_STANDALONE = {0x01, *range(0xD0, 0xD8)}
JPEG_IN_SCAN = {0x00, 0xFF, *range(0xD0, 0xD8)}
"""After 0xFF inside a scan's entropy-coded data, these bytes are a stuffed byte, fill or a restart marker, not a new segment."""


def jpeg_metadata_text(marker, body):
    identifier, separator, rest = body.partition(b"\x00")
    if not separator:
        identifier, rest = b"", body
    runs = text_runs(rest)
    return [ImagePart("IMAGE_TEXT", f"APP{marker - 0xE0} {shown(identifier.decode('latin-1'))} segment holds text: {shown(' | '.join(runs))}")] if runs else []


def end_of_scan(data, offset):
    while offset + 1 < len(data):
        if data[offset] == 0xFF and data[offset + 1] not in JPEG_IN_SCAN:
            return offset
        offset += 1
    return None


def jpeg_parts(data):
    parts = []
    offset = len(JPEG_START)
    while True:
        if offset + 2 > len(data) or data[offset] != 0xFF:
            return parts + [ImagePart("UNREAD_IMAGE", "the JPEG ends before its end marker")]
        marker = data[offset + 1]
        if marker == JPEG_END:
            return parts + trailing(data[offset + 2:], "the end marker")
        if marker in JPEG_STANDALONE or marker == 0xFF:
            offset += 1 if marker == 0xFF else 2
            continue
        (length,) = struct.unpack(">H", data[offset + 2:offset + 4])
        body = data[offset + 4:offset + 2 + length]
        offset += 2 + length
        if marker == JPEG_COMMENT:
            parts.append(ImagePart("IMAGE_TEXT", f"comment: {shown(body.decode('latin-1'))}"))
        elif marker in JPEG_METADATA:
            parts += jpeg_metadata_text(marker, body)
        if marker == JPEG_SCAN:
            offset = end_of_scan(data, offset)
            if offset is None:
                return parts + [ImagePart("UNREAD_IMAGE", "the JPEG ends before its end marker")]


def image_parts(data):
    """What an image holds besides its pixels: text chunks, comments, text in its metadata and data after its end marker.
    A file that is not an image the check reads is unread as a whole."""
    if data.startswith(PNG_SIGNATURE):
        return png_parts(data)
    if data.startswith(JPEG_START):
        return jpeg_parts(data)
    return [ImagePart("UNREAD_BINARY", "not a PNG or JPEG image")]
