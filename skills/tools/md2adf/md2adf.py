"""Markdown to Atlassian Document Format (ADF).

Usage: md2adf.py [FILE]   (reads standard input when no file is given)

Prints the ADF document as JSON. Covers headings, paragraphs, bullet and
ordered lists nested by indent, pipe tables, fenced code blocks, block quotes,
horizontal rules, and inline bold, italic, code and links.
"""
import json
import re
import sys

INLINE = re.compile(
    r"`(?P<code>[^`]+)`"
    r"|\*\*(?P<strong>.+?)\*\*"
    r"|\[(?P<label>[^\]]+)\]\((?P<href>[^)]+)\)"
    r"|\*(?P<star>[^*\s](?:[^*]*[^*\s])?)\*"
    r"|(?<!\w)_(?P<under>[^_\s](?:[^_]*[^_\s])?)_(?!\w)"
)
LIST = re.compile(r"^(\s*)([-*]|\d+\.)\s+(.*)$")
FENCE = re.compile(r"^\s*```(.*)$")
RULE = re.compile(r"^\s*(-{3,}|\*{3,}|_{3,})\s*$")


def inline(text, marks=()):
    out, pos = [], 0
    for m in INLINE.finditer(text):
        if m.start() > pos:
            out.append(text_node(text[pos:m.start()], marks))
        if m.group("code") is not None:
            out.append(text_node(m.group("code"), marks + ({"type": "code"},)))
        elif m.group("strong") is not None:
            out.extend(inline(m.group("strong"), marks + ({"type": "strong"},)))
        elif m.group("label") is not None:
            out.extend(inline(m.group("label"), marks + ({"type": "link", "attrs": {"href": m.group("href")}},)))
        else:
            out.extend(inline(m.group("star") or m.group("under"), marks + ({"type": "em"},)))
        pos = m.end()
    if pos < len(text):
        out.append(text_node(text[pos:], marks))
    return [n for n in out if n["text"]]


def text_node(text, marks):
    node = {"type": "text", "text": text.replace("\\|", "|")}
    if marks:
        # ADF allows code only alongside a link.
        if any(m["type"] == "code" for m in marks):
            marks = tuple(m for m in marks if m["type"] in ("code", "link"))
        node["marks"] = list(marks)
    return node


def paragraph(text):
    return {"type": "paragraph", "content": inline(text)}


def cells(line):
    return [c.strip() for c in re.split(r"(?<!\\)\|", line.strip())[1:-1]]


def table(rows):
    header, body = cells(rows[0]), [cells(r) for r in rows[2:]]

    def row(values, kind):
        return {"type": "tableRow", "content": [
            {"type": kind, "content": [paragraph(v) if v else {"type": "paragraph", "content": []}]} for v in values]}

    return {"type": "table", "attrs": {"isNumberColumnEnabled": False, "layout": "default"},
            "content": [row(header, "tableHeader")] + [row(b + [""] * (len(header) - len(b)), "tableCell") for b in body]}


def parse_list(lines, i):
    """Parses the list starting at lines[i]; returns (node, next index)."""
    first = LIST.match(lines[i])
    base, ordered = len(first.group(1)), first.group(2)[0].isdigit()
    items = []
    while i < len(lines):
        m = LIST.match(lines[i])
        if not m:
            indent = len(lines[i]) - len(lines[i].lstrip())
            if lines[i].strip() and items and indent > base:
                items[-1]["content"].append(paragraph(lines[i].strip()))
                i += 1
                continue
            break
        indent = len(m.group(1))
        if indent < base:
            break
        if indent > base:
            sub, i = parse_list(lines, i)
            items[-1]["content"].append(sub)
            continue
        if m.group(2)[0].isdigit() != ordered:
            break
        items.append({"type": "listItem", "content": [paragraph(m.group(3))]})
        i += 1
    return {"type": "orderedList" if ordered else "bulletList", "content": items}, i


def starts_block(line):
    stripped = line.lstrip()
    return (line.startswith("#") or stripped.startswith(("|", ">")) or LIST.match(line)
            or FENCE.match(line) or RULE.match(line))


def blocks(lines):
    content, i = [], 0
    while i < len(lines):
        line = lines[i]
        fence = FENCE.match(line)
        if not line.strip():
            i += 1
        elif fence:
            code, i = [], i + 1
            while i < len(lines) and not FENCE.match(lines[i]):
                code.append(lines[i])
                i += 1
            i += 1
            node = {"type": "codeBlock", "content": [{"type": "text", "text": "\n".join(code)}] if code else []}
            if fence.group(1).strip():
                node["attrs"] = {"language": fence.group(1).strip()}
            content.append(node)
        elif RULE.match(line):
            content.append({"type": "rule"})
            i += 1
        elif line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            content.append({"type": "heading", "attrs": {"level": min(level, 6)}, "content": inline(line[level:].strip())})
            i += 1
        elif line.lstrip().startswith(">"):
            quoted = []
            while i < len(lines) and lines[i].lstrip().startswith(">"):
                quoted.append(re.sub(r"^\s*> ?", "", lines[i]))
                i += 1
            content.append({"type": "blockquote", "content": blocks(quoted)})
        elif line.lstrip().startswith("|"):
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                rows.append(lines[i])
                i += 1
            content.append(table(rows))
        elif LIST.match(line):
            node, i = parse_list(lines, i)
            content.append(node)
        else:
            text = []
            while i < len(lines) and lines[i].strip() and not starts_block(lines[i]):
                text.append(lines[i].strip())
                i += 1
            content.append(paragraph(" ".join(text)))
    return content


def convert(markdown):
    return {"type": "doc", "version": 1, "content": blocks(markdown.split("\n"))}


if __name__ == "__main__":
    source = open(sys.argv[1]).read() if len(sys.argv) > 1 else sys.stdin.read()
    print(json.dumps(convert(source)))
