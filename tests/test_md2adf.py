import importlib.util
import io
import json
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills" / "tools" / "md2adf" / "md2adf.py"
spec = importlib.util.spec_from_file_location("md2adf", SCRIPT)
md2adf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(md2adf)


def body(md):
    doc = md2adf.convert(md)
    assert doc["type"] == "doc" and doc["version"] == 1
    return doc["content"]


def text(t, *marks):
    node = {"type": "text", "text": t}
    if marks:
        node["marks"] = list(marks)
    return node


def para(*nodes):
    return {"type": "paragraph", "content": list(nodes)}


STRONG = {"type": "strong"}
EM = {"type": "em"}
CODE = {"type": "code"}


class Blocks(unittest.TestCase):
    def test_a_heading_keeps_its_level(self):
        self.assertEqual(body("## Plan"), [{"type": "heading", "attrs": {"level": 2}, "content": [text("Plan")]}])

    def test_lines_of_one_paragraph_are_joined_and_blank_lines_split_paragraphs(self):
        self.assertEqual(body("one\ntwo\n\nthree"), [para(text("one two")), para(text("three"))])

    def test_a_bullet_list_holds_one_item_per_line(self):
        self.assertEqual(body("- a\n- b"), [{"type": "bulletList", "content": [
            {"type": "listItem", "content": [para(text("a"))]},
            {"type": "listItem", "content": [para(text("b"))]}]}])

    def test_an_ordered_list_nests_an_indented_bullet_list(self):
        self.assertEqual(body("1. a\n   - b"), [{"type": "orderedList", "content": [
            {"type": "listItem", "content": [para(text("a")), {"type": "bulletList", "content": [
                {"type": "listItem", "content": [para(text("b"))]}]}]}]}])

    def test_a_pipe_table_has_a_header_row_and_pads_short_rows(self):
        table = body("| a | b |\n|---|---|\n| 1 |")[0]
        self.assertEqual(table["type"], "table")
        header, row = table["content"]
        self.assertEqual([c["type"] for c in header["content"]], ["tableHeader", "tableHeader"])
        self.assertEqual(row["content"][0]["content"], [para(text("1"))])
        self.assertEqual(row["content"][1]["content"], [{"type": "paragraph", "content": []}])

    def test_a_fenced_code_block_keeps_its_lines_and_language(self):
        self.assertEqual(body("```bash\nls -la\n\necho # not a heading\n```"), [
            {"type": "codeBlock", "attrs": {"language": "bash"}, "content": [text("ls -la\n\necho # not a heading")]}])

    def test_a_fenced_code_block_without_a_language_has_no_attrs(self):
        self.assertEqual(body("```\nx\n```"), [{"type": "codeBlock", "content": [text("x")]}])

    def test_a_horizontal_rule_is_a_rule(self):
        self.assertEqual(body("a\n\n---\n\nb"), [para(text("a")), {"type": "rule"}, para(text("b"))])

    def test_a_block_quote_holds_its_paragraph(self):
        self.assertEqual(body("> quoted\n> on"), [{"type": "blockquote", "content": [para(text("quoted on"))]}])


class Inline(unittest.TestCase):
    def test_bold(self):
        self.assertEqual(body("a **b** c"), [para(text("a "), text("b", STRONG), text(" c"))])

    def test_italic_with_either_marker(self):
        self.assertEqual(body("*a* and _b_"), [para(text("a", EM), text(" and "), text("b", EM))])

    def test_snake_case_is_not_italic(self):
        self.assertEqual(body("snake_case_name"), [para(text("snake_case_name"))])

    def test_inline_code_keeps_markdown_inside_it(self):
        self.assertEqual(body("run `a **b**`"), [para(text("run "), text("a **b**", CODE))])

    def test_a_link(self):
        link = {"type": "link", "attrs": {"href": "https://example.com"}}
        self.assertEqual(body("[site](https://example.com)"), [para(text("site", link))])

    def test_code_inside_bold_drops_the_bold_because_adf_forbids_it(self):
        self.assertEqual(body("**see `x`**"), [para(text("see ", STRONG), text("x", CODE))])

    def test_an_escaped_pipe_in_a_table_cell_is_a_pipe(self):
        cell = body("| a \\| b |\n|---|")[0]["content"][0]["content"][0]
        self.assertEqual(cell["content"], [para(text("a | b"))])


class CommandLine(unittest.TestCase):
    def run_cli(self, args, stdin=""):
        return subprocess.run([sys.executable, str(SCRIPT), *args], input=stdin, capture_output=True, text=True, check=True).stdout

    def test_reads_standard_input_when_no_file_is_given(self):
        self.assertEqual(json.loads(self.run_cli([], "# T"))["content"][0]["type"], "heading")

    def test_reads_a_file(self):
        path = ROOT / "tests" / "fixture-md2adf.md"
        path.write_text("plain")
        try:
            self.assertEqual(json.loads(self.run_cli([str(path)]))["content"], [para(text("plain"))])
        finally:
            path.unlink()


if __name__ == "__main__":
    unittest.main()
