"""Reads an image SkillSpector skipped as binary content by its format, for anything it holds besides its pixels: text chunks,
comments, text in its metadata and data after its end marker."""
import re
import struct
import zlib
from typing import NamedTuple


class ImagePart(NamedTuple):
    rule: str
    evidence: str


IMAGE_RULES = frozenset({"IMAGE_TEXT", "IMAGE_TRAILING_DATA", "UNREAD_IMAGE", "UNREAD_BINARY"})

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_PIXEL_CHUNKS = frozenset({b"IHDR", b"PLTE", b"IDAT", b"IEND"})
"""The critical chunks, which hold the pixels and their layout; every other chunk, standard or not, is read for text."""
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
        elif kind not in PNG_PIXEL_CHUNKS and text_runs(body):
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
