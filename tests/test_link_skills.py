import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "link-skills.sh"
GIT_WORKFLOW = ROOT / "skills" / "engineering" / "git-workflow"
SKILL_FOLDERS = (".agents/skills", ".claude/skills")


def link_skills(home):
    return subprocess.run(
        ["bash", str(SCRIPT)],
        env={**os.environ, "HOME": str(home)},
        capture_output=True,
        text=True,
    )


def links(home):
    return {
        str(path.relative_to(home)): os.readlink(path)
        for folder in SKILL_FOLDERS
        for path in sorted((home / folder).iterdir())
        if path.is_symlink()
    }


class LinkSkills(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = pathlib.Path(temporary.name)

    def test_first_run_links_a_skill_into_every_skill_folder(self):
        link_skills(self.home)

        self.assertEqual(
            [links(self.home).get(f"{folder}/git-workflow") for folder in SKILL_FOLDERS],
            [str(GIT_WORKFLOW), str(GIT_WORKFLOW)],
        )

    def test_second_run_leaves_the_same_links(self):
        link_skills(self.home)
        first = links(self.home)

        link_skills(self.home)

        self.assertEqual(links(self.home), first)

    def test_a_foreign_folder_in_the_way_is_left_alone(self):
        foreign = self.home / ".claude/skills/git-workflow"
        foreign.mkdir(parents=True)
        (foreign / "SKILL.md").write_text("mine")

        link_skills(self.home)

        self.assertEqual((foreign / "SKILL.md").read_text(), "mine")

    def test_a_foreign_link_in_the_way_is_left_alone(self):
        foreign = self.home / ".claude/skills/git-workflow"
        foreign.parent.mkdir(parents=True)
        foreign.symlink_to(self.home / "elsewhere")

        link_skills(self.home)

        self.assertEqual(os.readlink(foreign), str(self.home / "elsewhere"))

    def test_a_foreign_file_in_the_way_is_reported_by_its_path(self):
        foreign = self.home / ".agents/skills/git-workflow"
        foreign.parent.mkdir(parents=True)
        foreign.write_text("mine")

        result = link_skills(self.home)

        self.assertIn(f"skipped {foreign}", result.stderr)

    def test_a_foreign_file_in_the_way_fails_the_run(self):
        foreign = self.home / ".agents/skills/git-workflow"
        foreign.parent.mkdir(parents=True)
        foreign.write_text("mine")

        result = link_skills(self.home)

        self.assertEqual(result.returncode, 1)

    def test_a_stale_link_it_made_is_pointed_at_the_skill(self):
        stale = self.home / ".claude/skills/git-workflow"
        stale.parent.mkdir(parents=True)
        stale.symlink_to(ROOT / "skills" / "tools" / "git-workflow")

        link_skills(self.home)

        self.assertEqual(os.readlink(stale), str(GIT_WORKFLOW))

    def test_a_clear_run_succeeds(self):
        result = link_skills(self.home)

        self.assertEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
