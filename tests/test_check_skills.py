import importlib.util
import pathlib
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("check_skills", ROOT / "scripts" / "check-skills.py")
check_skills = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_skills)


def skill(tmp, folder, text):
    path = pathlib.Path(tmp) / "skills" / "bucket" / folder / "SKILL.md"
    path.parent.mkdir(parents=True)
    path.write_text(text)
    return path


GOOD = "---\nname: find-reuse\ndescription: Finds code worth sharing.\nmetadata:\n  status: draft\n---\n\n# find-reuse\n"

BUILDS_ON = GOOD.replace("  status: draft\n", '  status: draft\n  builds-on: "example/base: tdd, code-review"\n')
LOCKED = frozenset({"example/locked"})


class CheckSkills(unittest.TestCase):
    def test_a_complete_skill_has_no_problems(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(check_skills.problems(skill(tmp, "find-reuse", GOOD), LOCKED), [])

    def test_a_skill_without_front_matter_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(check_skills.problems(skill(tmp, "x", "# x\n"), LOCKED), ["no front matter"])

    def test_each_missing_field_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = skill(tmp, "x", "---\nname: x\n---\n")
            self.assertEqual(check_skills.problems(path, LOCKED), ["no description", "no metadata.status"])

    def test_a_name_that_is_not_the_folder_name_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = skill(tmp, "other", GOOD)
            self.assertEqual(check_skills.problems(path, LOCKED), ["name 'find-reuse' is not the folder name 'other'"])

    def test_an_unknown_status_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = skill(tmp, "find-reuse", GOOD.replace("status: draft", "status: done"))
            self.assertEqual(check_skills.problems(path, LOCKED), ["status 'done' is not one of stub, draft, ready"])


    def test_a_builds_on_source_the_lock_does_not_hold_is_reported_by_its_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = skill(tmp, "find-reuse", BUILDS_ON)

            reported = check_skills.problems(path, LOCKED)

            self.assertIn("example/base", " ".join(reported))


if __name__ == "__main__":
    unittest.main()
