import importlib.util
import io
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("same_name", ROOT / "skills" / "engineering" / "find-reuse" / "same-name.py")
same_name = importlib.util.module_from_spec(spec)
spec.loader.exec_module(same_name)


def hit(file, name, line, rule="named-function"):
    return json.dumps({"ruleId": rule, "file": file, "range": {"start": {"line": line}},
                       "metaVariables": {"single": {"NAME": {"text": name}}}})


class SameName(unittest.TestCase):
    def test_lists_names_defined_in_two_or_more_files_with_every_place_most_files_first(self):
        stream = "\n".join([
            hit("a.ts", "sleep", 3), hit("b.ts", "sleep", 9), hit("c.ts", "sleep", 1),
            hit("a.ts", "parseArgs", 10), hit("d.ts", "parseArgs", 4),
            hit("a.ts", "main", 50),
        ])
        self.assertEqual(same_name.group(io.StringIO(stream)), [
            ("sleep", ["a.ts:4", "b.ts:10", "c.ts:2"]),
            ("parseArgs", ["a.ts:11", "d.ts:5"]),
        ])

    def test_two_definitions_in_one_file_do_not_count_as_shared(self):
        stream = "\n".join([hit("a.ts", "helper", 1), hit("a.ts", "helper", 20)])
        self.assertEqual(same_name.group(io.StringIO(stream)), [])

    def test_hits_from_other_rules_are_ignored(self):
        stream = "\n".join([hit("a.ts", "x", 1, "env-read"), hit("b.ts", "x", 1, "env-read")])
        self.assertEqual(same_name.group(io.StringIO(stream)), [])

    def test_names_can_be_ignored(self):
        stream = "\n".join([hit("a.ts", "main", 1), hit("b.ts", "main", 1)])
        self.assertEqual(same_name.group(io.StringIO(stream), ignore={"main"}), [])


if __name__ == "__main__":
    unittest.main()
