import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "skills" / "engineering" / "skill-vetting"))
import plugin_list  # noqa: E402
from plugin_list import Unpublishable  # noqa: E402

COMMIT = "0123456789abcdef0123456789abcdef01234567"


class PublishedFolders(unittest.TestCase):
    def test_each_folder_is_read_without_its_leading_dot(self):
        self.assertEqual(plugin_list.published_folders('{"skills": ["./skills/engineering/tdd"]}'), ["skills/engineering/tdd"])

    def test_no_published_skills_is_refused(self):
        with self.assertRaisesRegex(Unpublishable, "publishes no skills"):
            plugin_list.published_folders('{"skills": []}')

    def test_a_folder_outside_skills_is_refused(self):
        with self.assertRaisesRegex(Unpublishable, "docs/tdd"):
            plugin_list.published_folders('{"skills": ["./docs/tdd"]}')

    def test_a_folder_that_climbs_out_is_refused(self):
        with self.assertRaisesRegex(Unpublishable, "skills/../other"):
            plugin_list.published_folders('{"skills": ["./skills/../other"]}')

    def test_a_folder_naming_a_commit_is_refused(self):
        with self.assertRaisesRegex(Unpublishable, "skills/tdd#"):
            plugin_list.published_folders(f'{{"skills": ["./skills/tdd#{COMMIT}"]}}')

    def test_a_folder_with_a_capital_letter_is_refused(self):
        with self.assertRaises(Unpublishable):
            plugin_list.published_folders('{"skills": ["./skills/TDD"]}')
