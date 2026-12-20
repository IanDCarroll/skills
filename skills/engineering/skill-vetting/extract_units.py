"""Reads the text of a file by its type, with the type's real boundaries, so SkillSpector's rules can run over each piece of text
alone: an XML file's text nodes, comments, CDATA sections and attribute values, and a JavaScript or TypeScript file's string,
template-literal and comment bodies. Static reading only: nothing here runs or evaluates the file."""
import html
import pathlib
import re
from typing import NamedTuple


class Unit(NamedTuple):
    line: int
    text: str


def line_at(text, offset):
    return text.count("\n", 0, offset) + 1


XML_PART = re.compile(r"<!--(?P<comment>.*?)-->|<!\[CDATA\[(?P<cdata>.*?)\]\]>|(?P<tag><[^>]*>)|(?P<text>[^<]+)", re.DOTALL)
XML_ATTRIBUTE_VALUE = re.compile(r"=\s*(?:\"(?P<double>[^\"]*)\"|'(?P<single>[^']*)')")


def xml_units(text):
    units = []
    for part in XML_PART.finditer(text):
        if part["tag"]:
            units += [Unit(line_at(text, part.start() + value.start()), html.unescape(value["double"] if value["double"] is not None else value["single"])) for value in XML_ATTRIBUTE_VALUE.finditer(part["tag"])]
        elif part["comment"] is not None:
            units.append(Unit(line_at(text, part.start("comment")), part["comment"]))
        elif part["cdata"] is not None:
            units.append(Unit(line_at(text, part.start("cdata")), part["cdata"]))
        elif part["text"].strip():
            units.append(Unit(line_at(text, part.start("text")), html.unescape(part["text"])))
    return units


ENDS_AN_OPERAND = re.compile(r"[\w$)\]]")
"""A slash after one of these divides; after anything else it starts a regular expression."""


class TypeScriptReader:
    def __init__(self, text):
        self.text = text
        self.units = []

    def unit(self, start, end):
        self.units.append(Unit(line_at(self.text, start), self.text[start:end]))

    def quoted(self, at, quote):
        """A string's body, honoring escapes; a string left open ends at the end of its line or of the file."""
        offset = at + 1
        while offset < len(self.text) and self.text[offset] not in (quote, "\n"):
            offset += 2 if self.text[offset] == "\\" else 1
        self.unit(at + 1, min(offset, len(self.text)))
        return offset + 1

    def template(self, at):
        """A template literal's text on each side of its expressions, each expression read as code."""
        start = offset = at + 1
        while offset < len(self.text) and self.text[offset] != "`":
            if self.text[offset] == "\\":
                offset += 2
            elif self.text.startswith("${", offset):
                if offset > start:
                    self.unit(start, offset)
                offset = start = self.code(offset + 2, in_expression=True)
            else:
                offset += 1
        if offset > start:
            self.unit(start, min(offset, len(self.text)))
        return offset + 1

    def regular_expression(self, at):
        offset, in_class = at + 1, False
        while offset < len(self.text) and self.text[offset] != "\n" and (in_class or self.text[offset] != "/"):
            if self.text[offset] == "\\":
                offset += 1
            elif self.text[offset] in "[]":
                in_class = self.text[offset] == "["
            offset += 1
        return offset + 1

    def code(self, offset, in_expression=False):
        """Code up to the end of the file, or to the brace that closes a template expression."""
        depth, last = 0, ""
        while offset < len(self.text):
            character = self.text[offset]
            if character in "\"'":
                offset, last = self.quoted(offset, character), "x"
            elif character == "`":
                offset, last = self.template(offset), "x"
            elif self.text.startswith("//", offset):
                end = self.text.find("\n", offset)
                end = len(self.text) if end == -1 else end
                self.unit(offset + 2, end)
                offset = end
            elif self.text.startswith("/*", offset):
                end = self.text.find("*/", offset + 2)
                end = len(self.text) if end == -1 else end
                self.unit(offset + 2, end)
                offset = end + 2
            elif character == "/" and not ENDS_AN_OPERAND.match(last):
                offset, last = self.regular_expression(offset), "x"
            elif character == "}" and in_expression and depth == 0:
                return offset + 1
            else:
                depth += {"{": 1, "}": -1}.get(character, 0)
                last = last if character.isspace() else character
                offset += 1
        return offset


def typescript_units(text):
    reader = TypeScriptReader(text)
    reader.code(0)
    return reader.units


TYPESCRIPT_SUFFIXES = frozenset({".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts"})


def reader_for(path, text):
    """Our reader for a file's type, by its name and its reading function; an XML file is known by its suffix or its declaration."""
    if pathlib.PurePath(path).suffix in TYPESCRIPT_SUFFIXES:
        return "TypeScript", typescript_units
    if pathlib.PurePath(path).suffix == ".xml" or text.startswith("<?xml"):
        return "XML", xml_units
    return "", None
