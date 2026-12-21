import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def section(heading):
    text = (ROOT / "CLAUDE.md").read_text()
    found = re.search(rf"^## {heading}\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    return found.group(1) if found else ""


class PstackSection(unittest.TestCase):
    def test_says_pstack_lives_in_the_agents_pstack_folder(self):
        text = section("pstack")

        self.assertIn("`<pstack>` is `.agents/pstack`", text)

    def test_maps_pstack_tdd_to_its_installed_name(self):
        text = section("pstack")

        self.assertIn("`pstack-tdd`", text)

    def test_maps_pstack_teach_to_its_installed_name(self):
        text = section("pstack")

        self.assertIn("`pstack-teach`", text)


if __name__ == "__main__":
    unittest.main()
