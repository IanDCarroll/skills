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


if __name__ == "__main__":
    unittest.main()
