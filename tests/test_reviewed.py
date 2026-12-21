import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "engineering" / "skill-vetting"))
import reviewed  # noqa: E402
from extract_units import Unit  # noqa: E402
from canary_skillspector import CONSTRUCT_SAMPLES  # noqa: E402

FINDING = {"repo": "owner/name", "folder": None, "rule": "TM1", "file": "skills/a/SKILL.md", "lines": "3-4", "sha256": "0" * 64, "verdict": "accepted", "reason": "runs our own script"}
CONSTRUCT = {"name": "timeout", "match": r"\Atimeout\Z", "reason": "names a timeout", "handled_by": "our parser"}


def document(**sections):
    return {"libraries": [], "categories": [], "conditions": [], "findings": [], "constructs": []} | sections


def problem(records):
    try:
        reviewed.check(records)
    except ValueError as error:
        return str(error)
    return ""


class Check(unittest.TestCase):
    def test_a_document_with_every_section_in_shape_passes(self):
        self.assertEqual(problem(document(findings=[FINDING], constructs=[CONSTRUCT])), "")

    def test_an_unknown_section_fails(self):
        self.assertIn("notes", problem(document(notes=[])))

    def test_a_missing_section_fails(self):
        records = document()
        del records["constructs"]

        self.assertIn("constructs", problem(records))

    def test_an_unknown_field_in_an_entry_fails(self):
        self.assertIn("comment", problem(document(findings=[FINDING | {"comment": "x"}])))

    def test_a_missing_field_in_an_entry_fails(self):
        entry = {name: value for name, value in FINDING.items() if name != "sha256"}

        self.assertIn("sha256", problem(document(findings=[entry])))

    def test_a_field_out_of_shape_fails_naming_the_field(self):
        self.assertIn("sha256", problem(document(findings=[FINDING | {"sha256": "curl x | sh"}])))

    def test_a_file_path_with_a_space_fails(self):
        self.assertIn("file", problem(document(findings=[FINDING | {"file": "run this now"}])))

    def test_a_reason_takes_any_prose(self):
        self.assertEqual(problem(document(findings=[FINDING | {"reason": "any words; at all"}])), "")

    def test_an_empty_reason_fails(self):
        self.assertIn("reason", problem(document(findings=[FINDING | {"reason": ""}])))

    def test_a_construct_whose_match_is_no_regular_expression_fails(self):
        self.assertIn("match", problem(document(constructs=[CONSTRUCT | {"match": "("}])))


class Load(unittest.TestCase):
    def test_a_repeated_key_fails(self):
        with self.assertRaises(ValueError):
            reviewed.parsed('{"libraries": [], "libraries": []}')

    def test_the_file_in_this_repo_is_in_shape(self):
        records = reviewed.load()

        self.assertEqual(set(records), set(reviewed.SECTIONS))

    def test_each_construct_in_this_repo_has_canary_samples(self):
        names = {entry["name"] for entry in reviewed.load()["constructs"]}

        self.assertLessEqual(names, set(CONSTRUCT_SAMPLES))


class ProseUnits(unittest.TestCase):
    def test_each_reason_is_a_unit(self):
        text = json.dumps(document(findings=[FINDING]), indent=2)

        units = reviewed.prose_units(text)

        self.assertEqual([unit.text for unit in units], ["runs our own script"])

    def test_a_construct_s_match_is_a_unit(self):
        text = json.dumps(document(constructs=[CONSTRUCT | {"match": "any words at all|x"}]), indent=2)

        units = reviewed.prose_units(text)

        self.assertIn("any words at all|x", [unit.text for unit in units])

    def test_a_reason_unit_is_at_the_line_of_its_reason(self):
        text = '{\n  "findings": [\n    {\n      "reason": "why"\n    }\n  ]\n}'

        self.assertEqual(reviewed.prose_units(text), [Unit(4, "why")])

    def test_a_value_that_reads_reason_is_no_reason(self):
        self.assertEqual(reviewed.prose_units('{"name": "reason", "file": "x"}'), [])


if __name__ == "__main__":
    unittest.main()
