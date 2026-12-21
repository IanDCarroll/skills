import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "skills" / "engineering" / "skill-vetting"))
from short_environment import short_environment  # noqa: E402


class ShortEnvironment(unittest.TestCase):
    def test_the_path_is_kept(self):
        self.assertEqual(short_environment({"PATH": "/bin"})["PATH"], "/bin")

    def test_a_proxy_is_kept(self):
        self.assertEqual(short_environment({"https_proxy": "http://proxy.invalid"})["https_proxy"], "http://proxy.invalid")

    def test_a_token_is_left_out(self):
        self.assertNotIn("GITHUB_TOKEN", short_environment({"PATH": "/bin", "GITHUB_TOKEN": "planted-token"}))

    def test_telemetry_is_off(self):
        self.assertEqual(short_environment({})["DO_NOT_TRACK"], "1")


if __name__ == "__main__":
    unittest.main()
