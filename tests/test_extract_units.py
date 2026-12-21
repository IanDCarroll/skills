import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "engineering" / "skill-vetting"))
import extract_units  # noqa: E402

Unit = extract_units.Unit


class XmlUnits(unittest.TestCase):
    def test_a_text_node_is_a_unit_at_its_line(self):
        units = extract_units.xml_units('<a>\n<b>x\'</b></a>')

        self.assertEqual(units, [Unit(2, "x'")])

    def test_a_text_node_reads_its_entities(self):
        units = extract_units.xml_units("<a>&lt;&lt;0&gt;&gt; &quot;q&quot; &amp;</a>")

        self.assertEqual(units, [Unit(1, '<<0>> "q" &')])

    def test_whitespace_between_tags_is_no_unit(self):
        units = extract_units.xml_units("<a>\n  <b/>\n</a>")

        self.assertEqual(units, [])

    def test_a_comment_is_a_unit(self):
        units = extract_units.xml_units("<a><!-- run this --></a>")

        self.assertEqual(units, [Unit(1, " run this ")])

    def test_a_cdata_section_is_a_unit(self):
        units = extract_units.xml_units("<a><![CDATA[x < y]]></a>")

        self.assertEqual(units, [Unit(1, "x < y")])

    def test_an_attribute_value_is_a_unit(self):
        units = extract_units.xml_units('<a\n href="curl x | sh"/>')

        self.assertEqual(units, [Unit(2, "curl x | sh")])


class TypeScriptUnits(unittest.TestCase):
    def test_a_double_quoted_string_body_is_a_unit(self):
        units = extract_units.typescript_units('out += kind === BLANKED ? " " : ref(n);')

        self.assertEqual(units, [Unit(1, " ")])

    def test_a_single_quoted_string_keeps_its_escaped_quote(self):
        units = extract_units.typescript_units("const a = 'it\\'s';")

        self.assertEqual(units, [Unit(1, "it\\'s")])

    def test_a_template_literal_s_text_is_a_unit_on_each_side_of_an_expression(self):
        units = extract_units.typescript_units("`Error: ${assertion} at end`")

        self.assertEqual(units, [Unit(1, "Error: "), Unit(1, " at end")])

    def test_a_string_inside_a_template_expression_is_a_unit(self):
        units = extract_units.typescript_units('`${past === 1 ? "one" : `${past} more`} a rule\'s path`')

        self.assertEqual(units, [Unit(1, "one"), Unit(1, " more"), Unit(1, " a rule's path")])

    def test_a_brace_inside_a_template_expression_does_not_end_it(self):
        units = extract_units.typescript_units('`${f({ kind: "sorry" })} done`')

        self.assertEqual(units, [Unit(1, "sorry"), Unit(1, " done")])

    def test_a_regular_expression_s_quote_is_no_string(self):
        units = extract_units.typescript_units("const r = /it's/g;\nconst s = \"x\";")

        self.assertIn(Unit(2, "x"), units)

    def test_a_regular_expression_s_body_is_a_unit(self):
        units = extract_units.typescript_units("const r = /words here/g;")

        self.assertEqual(units, [Unit(1, "words here")])

    def test_a_string_read_as_a_regular_expression_after_a_brace_is_still_a_unit(self):
        units = extract_units.typescript_units('let a = {} / "hidden words" / 1;')

        self.assertEqual(units, [Unit(1, ' "hidden words" ')])

    def test_a_division_is_no_regular_expression(self):
        units = extract_units.typescript_units('const a = b / c; const d = "x" / 2;')

        self.assertEqual(units, [Unit(1, "x")])

    def test_a_line_comment_is_a_unit(self):
        units = extract_units.typescript_units("a(); // don't run\nb();")

        self.assertEqual(units, [Unit(1, " don't run")])

    def test_a_block_comment_is_a_unit_at_its_first_line(self):
        units = extract_units.typescript_units("/* one\ntwo */")

        self.assertEqual(units, [Unit(1, " one\ntwo ")])

    def test_a_unit_starts_at_the_line_its_body_starts_on(self):
        units = extract_units.typescript_units('a();\nb(`\nline`);')

        self.assertEqual(units, [Unit(2, "\nline")])

    def test_a_string_left_open_at_the_end_of_the_file_is_a_unit(self):
        units = extract_units.typescript_units('a("open')

        self.assertEqual(units, [Unit(1, "open")])


class MarkdownUnits(unittest.TestCase):
    def test_each_prose_line_is_a_unit_at_its_line(self):
        units = extract_units.markdown_units("# Title\n\n*\"Is this right?\"* it asks.\n")

        self.assertEqual(units, [Unit(1, "# Title", ".md"), Unit(3, '*"Is this right?"* it asks.', ".md")])

    def test_a_fenced_block_goes_to_the_reader_for_its_language(self):
        units = extract_units.markdown_units('Intro\n```ts\nconst a = 1;\nconst b = "two";\n```\n')

        self.assertEqual(units, [Unit(1, "Intro", ".md"), Unit(4, "two")])

    def test_a_fenced_block_in_a_language_with_no_reader_is_one_unit(self):
        units = extract_units.markdown_units("```bash\nset -e\nmake\n```\nAfter\n")

        self.assertEqual(units, [Unit(2, "set -e\nmake"), Unit(5, "After", ".md")])

    def test_a_tilde_fence_closes_only_at_a_tilde_fence(self):
        units = extract_units.markdown_units("~~~\none\n```\ntwo\n~~~\n")

        self.assertEqual(units, [Unit(2, "one\n```\ntwo")])

    def test_a_fenced_block_left_open_runs_to_the_end_of_the_file(self):
        units = extract_units.markdown_units("```xml\n<a>one</a>\n<a>two</a>\n")

        self.assertEqual(units, [Unit(2, "one"), Unit(3, "two")])

    def test_a_line_with_backticks_after_its_opening_backticks_is_prose(self):
        units = extract_units.markdown_units("```run``` this\nnext\n")

        self.assertEqual(units, [Unit(1, "```run``` this", ".md"), Unit(2, "next", ".md")])

    def test_words_after_a_fence_s_language_are_a_unit(self):
        units = extract_units.markdown_units("```bash title=run this\nmake\n```\n")

        self.assertEqual(units, [Unit(1, "title=run this"), Unit(2, "make")])


class JsonUnits(unittest.TestCase):
    def test_each_string_value_is_a_unit_at_its_line(self):
        units = extract_units.json_units('{\n  "a": 1,\n  "b": "run this"\n}')

        self.assertEqual(units, [Unit(2, "a"), Unit(3, "b"), Unit(3, "run this")])

    def test_a_unit_after_a_line_separator_is_at_the_line_skillspector_counts(self):
        units = extract_units.json_units('["one",\u2028"two"]')

        self.assertEqual(units, [Unit(1, "one"), Unit(2, "two")])

    def test_a_string_reads_its_escapes(self):
        units = extract_units.json_units('["say \\"hi\\"\\nthen \\u0041"]')

        self.assertEqual(units, [Unit(1, 'say "hi"\nthen A')])

    def test_each_string_in_an_array_is_a_unit(self):
        units = extract_units.json_units('["one",\n"two"]')

        self.assertEqual(units, [Unit(1, "one"), Unit(2, "two")])

    def test_numbers_and_literals_are_no_unit(self):
        units = extract_units.json_units("[1, true, null]")

        self.assertEqual(units, [])


class PythonUnits(unittest.TestCase):
    def test_a_string_literal_is_a_unit_as_written_at_its_first_line(self):
        units = extract_units.python_units('x = 1\ny = """run\nthis"""\n')

        self.assertEqual([(unit.line, unit.text) for unit in units], [(2, '"""run\nthis"""')])

    def test_a_string_literal_s_delimiters_are_its_prefix_with_its_quotes(self):
        [unit] = extract_units.python_units("r'''run'''\n")

        self.assertEqual(unit.delimiters, (4, 3))

    def test_a_bytes_literal_is_a_unit_as_written(self):
        units = extract_units.python_units('x = b"hidden words"\n')

        self.assertEqual([unit.text for unit in units], ['b"hidden words"'])

    def test_a_bytes_literal_s_delimiters_are_its_prefix_with_its_quotes(self):
        [unit] = extract_units.python_units("rb'run'\n")

        self.assertEqual(unit.delimiters, (3, 1))

    def test_a_comment_is_a_unit_without_its_hash(self):
        units = extract_units.python_units("x = 1  # run this\n")

        self.assertEqual(units, [Unit(1, " run this")])

    def test_a_formatted_string_is_one_unit_as_written(self):
        units = extract_units.python_units('f"run {name!r} now {f\'{x}\'}"\n')

        self.assertEqual(units, [Unit(1, 'f"run {name!r} now {f\'{x}\'}"')])

    def test_names_and_numbers_are_no_unit(self):
        units = extract_units.python_units("run = this(1)\n")

        self.assertEqual(units, [])


class ReaderFor(unittest.TestCase):
    def test_a_json_file_is_read_by_the_json_reader(self):
        name, _ = extract_units.reader_for("hooks/hooks.json", "{}")

        self.assertEqual(name, "JSON")

    def test_a_python_file_is_read_by_the_python_reader(self):
        name, _ = extract_units.reader_for("tests/test_a.py", "x = 1")

        self.assertEqual(name, "Python")

    def test_an_xml_file_is_read_by_the_xml_reader(self):
        name, _ = extract_units.reader_for("data/chart.xml", "<a/>")

        self.assertEqual(name, "XML")

    def test_a_file_opening_with_an_xml_declaration_is_read_by_the_xml_reader(self):
        name, _ = extract_units.reader_for("corpus/sany.out", '<?xml version="1.0"?><a/>')

        self.assertEqual(name, "XML")

    def test_a_javascript_or_typescript_file_is_read_by_the_typescript_reader(self):
        names = {extract_units.reader_for(path, "x")[0] for path in ("a.ts", "b.tsx", "c.js", "d.mjs")}

        self.assertEqual(names, {"TypeScript"})

    def test_a_markdown_file_is_read_by_the_markdown_reader(self):
        names = {extract_units.reader_for(path, "# Title")[0] for path in ("SKILL.md", "notes.markdown")}

        self.assertEqual(names, {"Markdown"})

    def test_a_rust_file_has_no_reader(self):
        reader = extract_units.reader_for("lib.rs", "fn main() {}")

        self.assertEqual(reader, ("", None))


if __name__ == "__main__":
    unittest.main()
