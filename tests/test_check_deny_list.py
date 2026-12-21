import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import check_deny_list  # noqa: E402


class CheckDenyList(unittest.TestCase):
    def test_comments_and_blank_lines_are_not_terms(self):
        self.assertEqual(check_deny_list.terms("# a comment\n\nacme\n  \n"), ["acme"])

    def test_a_term_is_matched_without_regard_to_case(self):
        self.assertEqual(check_deny_list.hits("Built for ACME today", ["acme"]), [(1, "acme")])

    def test_a_term_is_a_regular_expression(self):
        self.assertEqual(check_deny_list.hits("one\nsee ACME-42\n", [r"\bacme-[0-9]+\b"]), [(2, r"\bacme-[0-9]+\b")])

    def test_clean_text_has_no_hits(self):
        self.assertEqual(check_deny_list.hits("nothing here", ["acme"]), [])


if __name__ == "__main__":
    unittest.main()
