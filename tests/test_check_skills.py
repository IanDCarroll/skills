import contextlib
import importlib.util
import io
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


class CheckSkills(unittest.TestCase):
    def test_a_complete_skill_has_no_problems(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(check_skills.problems(skill(tmp, "find-reuse", GOOD)), [])

    def test_a_skill_without_front_matter_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(check_skills.problems(skill(tmp, "x", "# x\n")), ["no front matter"])

    def test_each_missing_field_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = skill(tmp, "x", "---\nname: x\n---\n")
            self.assertEqual(check_skills.problems(path), ["no description", "no metadata.status"])

    def test_a_name_that_is_not_the_folder_name_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = skill(tmp, "other", GOOD)
            self.assertEqual(check_skills.problems(path), ["name 'find-reuse' is not the folder name 'other'"])

    def test_an_unknown_status_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = skill(tmp, "find-reuse", GOOD.replace("status: draft", "status: done"))
            self.assertEqual(check_skills.problems(path), ["status 'done' is not one of stub, draft, ready"])

    def test_two_skills_with_one_name_in_different_buckets_are_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            for bucket in ("discovery", "engineering"):
                path = pathlib.Path(tmp) / "skills" / bucket / "find-reuse" / "SKILL.md"
                path.parent.mkdir(parents=True)
                path.write_text(GOOD)
            with contextlib.redirect_stdout(io.StringIO()) as printed:
                self.assertEqual(check_skills.main(pathlib.Path(tmp)), 1)
            self.assertIn("find-reuse is the name of more than one skill", printed.getvalue())
            self.assertEqual(check_skills.duplicate_names(pathlib.Path(tmp)),
                             ["find-reuse is the name of more than one skill: "
                              "skills/discovery/find-reuse, skills/engineering/find-reuse"])

    def test_distinct_names_are_not_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill(tmp, "find-reuse", GOOD)
            self.assertEqual(check_skills.duplicate_names(pathlib.Path(tmp)), [])


if __name__ == "__main__":
    unittest.main()
