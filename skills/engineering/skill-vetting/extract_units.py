"""Reads the text of a file by its type, with the type's real boundaries, so SkillSpector's rules can run over each piece of text
alone: an XML file's text nodes, comments, CDATA sections and attribute values, and a JavaScript or TypeScript file's string,
template-literal, regular-expression and comment bodies, a JSON file's strings, a Python file's string and bytes literals as written and comments, and a Markdown file's
prose lines and fenced code blocks, each block by the reader for its language. Static reading only: nothing here runs or evaluates the file."""
import ast
import html
import io
import json
import pathlib
import re
import tokenize
from typing import NamedTuple


class Unit(NamedTuple):
    """A piece of text at its line, the suffix of the file SkillSpector reads it as, and how many characters open and close a
    string literal around its content."""
    line: int
    text: str
    suffix: str = ".txt"
    delimiters: tuple = (0, 0)


LINE_BREAK = re.compile(r"\r\n|[\r\n\v\f\x1c-\x1e\x85\u2028\u2029]")
"""Every line break str.splitlines() splits at, which SkillSpector also counts lines by."""


def line_at(text, offset):
    return len(LINE_BREAK.findall(text, 0, offset)) + 1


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
        """A regular expression's body; a division taken for one still has its text read, so nothing between the slashes is skipped."""
        offset, in_class = at + 1, False
        while offset < len(self.text) and self.text[offset] != "\n" and (in_class or self.text[offset] != "/"):
            if self.text[offset] == "\\":
                offset += 1
            elif self.text[offset] in "[]":
                in_class = self.text[offset] == "["
            offset += 1
        self.unit(at + 1, min(offset, len(self.text)))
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


JSON_STRING = re.compile(r'"(?:[^"\\\n]|\\.)*"')
"""Outside its strings a JSON document holds no quote, so each match is one whole string, a key or a value."""


def json_units(text):
    return [Unit(line_at(text, match.start()), json.loads(match.group())) for match in JSON_STRING.finditer(text)]


def string_delimiters(literal):
    """The length of a string literal's prefix with its opening quotes, and of its closing quotes."""
    prefix = len(literal) - len(literal.lstrip("rRuUbB"))
    quotes = 3 if literal[prefix:prefix + 3] in ('"""', "'''") else 1
    return prefix + quotes, quotes


def python_string_unit(text, node):
    """A string literal as written; a plain one keeps its delimiters, a formatted one is whole, its fields in it."""
    literal = ast.get_source_segment(text, node)
    return Unit(node.lineno, literal, delimiters=(0, 0) if isinstance(node, ast.JoinedStr) else string_delimiters(literal))


def python_units(text):
    """Each string and bytes literal as written, a formatted string whole with its fields, and each comment, in the order they appear."""
    tree = ast.parse(text)
    in_formatted = {id(inner) for node in ast.walk(tree) if isinstance(node, ast.JoinedStr) for inner in ast.walk(node) if inner is not node}
    strings = [((node.lineno, node.col_offset), python_string_unit(text, node)) for node in ast.walk(tree) if id(node) not in in_formatted and (isinstance(node, ast.JoinedStr) or isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes)))]
    comments = [(token.start, Unit(token.start[0], token.string[1:])) for token in tokenize.generate_tokens(io.StringIO(text).readline) if token.type == tokenize.COMMENT]
    return [unit for _, unit in sorted(strings + comments, key=lambda found: found[0])]


TYPESCRIPT_SUFFIXES = frozenset({".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts"})

FENCE_OPENING = re.compile(r" {0,3}(?P<fence>`{3,}|~{3,})\s*(?P<language>[^\s`]*)\s*(?P<rest>.*)")
FENCE_READERS = {name: typescript_units for name in ("ts", "typescript", "tsx", "js", "javascript", "jsx", "mjs", "cjs", "mts", "cts")} | {"xml": xml_units}


def fence_opening(line):
    """A backtick fence's info string holds no backtick; a line that has one is prose with inline code."""
    opening = FENCE_OPENING.fullmatch(line)
    return None if opening and opening["fence"][0] == "`" and "`" in opening["rest"] else opening


def closes(line, fence):
    stripped = line.strip()
    return stripped.startswith(fence) and set(stripped) == {fence[0]}


def fenced_block_units(lines, first_line, language):
    """A fenced block's units by the reader for its language; in a language with no reader, the block is one unit."""
    text = "\n".join(lines)
    reader = FENCE_READERS.get(language.lower())
    if reader:
        return [Unit(first_line + unit.line - 1, unit.text) for unit in reader(text)]
    return [Unit(first_line, text)] if text.strip() else []


def markdown_units(text):
    """Each prose line alone, read as Markdown, so a quote in prose is no shell quote, and each fenced code block by the reader for its
    language; a block left open runs to the end."""
    lines = text.split("\n")
    units, number = [], 0
    while number < len(lines):
        opening = fence_opening(lines[number])
        if not opening:
            if lines[number].strip():
                units.append(Unit(number + 1, lines[number], ".md"))
            number += 1
            continue
        if opening["rest"]:
            units.append(Unit(number + 1, opening["rest"]))
        end = next((index for index in range(number + 1, len(lines)) if closes(lines[index], opening["fence"])), len(lines))
        units += fenced_block_units(lines[number + 1:end], number + 2, opening["language"])
        number = end + 1
    return units


def reader_for(path, text):
    """Our reader for a file's type, by its name and its reading function; an XML file is known by its suffix or its declaration."""
    if pathlib.PurePath(path).suffix in TYPESCRIPT_SUFFIXES:
        return "TypeScript", typescript_units
    if pathlib.PurePath(path).suffix in (".md", ".markdown"):
        return "Markdown", markdown_units
    if pathlib.PurePath(path).suffix == ".xml" or text.startswith("<?xml"):
        return "XML", xml_units
    if pathlib.PurePath(path).suffix == ".json":
        return "JSON", json_units
    if pathlib.PurePath(path).suffix == ".py":
        return "Python", python_units
    return "", None
