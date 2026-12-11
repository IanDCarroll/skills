---
name: md2adf
description: Converts Markdown to Atlassian Document Format JSON so rich text can be posted to a tracker or wiki that takes ADF. Use when a description, comment or page body must be sent as ADF.
metadata:
  status: ready
---

# md2adf

Turns Markdown into an ADF document. Python 3 standard library only, so it runs wherever `python3` does.

## Use

```bash
python3 <skill-folder>/md2adf.py body.md > body.json
some-command | python3 <skill-folder>/md2adf.py > body.json
```

It prints `{"type": "doc", "version": 1, "content": [...]}`. Put that object where the API wants the rich-text body, for example a ticket's `description` or a comment's `body`.

## What it converts

- Headings, paragraphs (lines joined until a blank line), block quotes, horizontal rules
- Bullet and ordered lists, nested by indent, with indented continuation lines
- Pipe tables: the first row is the header; short rows are padded; `\|` is a literal pipe
- Fenced code blocks, with the language when one is given
- Inline `**bold**`, `*italic*` or `_italic_`, `` `code` `` and `[links](https://example.com)`

ADF allows inline code only alongside a link, so code inside bold or italic keeps just the code mark.

## Not covered

Images, task lists, HTML, footnotes and nested block quotes. Write around them, or extend the converter with a test first.
