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

        self.assertEqual(units, [Unit(2, "x")])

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


class ReaderFor(unittest.TestCase):
    def test_an_xml_file_is_read_by_the_xml_reader(self):
        name, _ = extract_units.reader_for("data/chart.xml", "<a/>")

        self.assertEqual(name, "XML")

    def test_a_file_opening_with_an_xml_declaration_is_read_by_the_xml_reader(self):
        name, _ = extract_units.reader_for("corpus/sany.out", '<?xml version="1.0"?><a/>')

        self.assertEqual(name, "XML")

    def test_a_javascript_or_typescript_file_is_read_by_the_typescript_reader(self):
        names = {extract_units.reader_for(path, "x")[0] for path in ("a.ts", "b.tsx", "c.js", "d.mjs")}

        self.assertEqual(names, {"TypeScript"})

    def test_a_markdown_file_has_no_reader(self):
        reader = extract_units.reader_for("SKILL.md", "# Title")

        self.assertEqual(reader, ("", None))


if __name__ == "__main__":
    unittest.main()
