import json
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "check-pins.py"
COMMIT = "d1478fcb140db0b93c0c8df17bcfd311844749d0"
PIN = f"owner/library v1.2.3 {COMMIT}\n"


def entry(ref="v1.2.3", sha=COMMIT, url="https://github.com/owner/library.git"):
    return {"name": "library", "source": {"source": "url", "url": url, "ref": ref, "sha": sha}}


def check_pins(root, pins, plugins):
    (root / "pins.txt").write_text(pins)
    (root / ".claude-plugin").mkdir()
    (root / ".claude-plugin" / "marketplace.json").write_text(json.dumps({"plugins": plugins}))
    return subprocess.run(["python3", str(SCRIPT), str(root)], capture_output=True, text=True)


class CheckPins(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = pathlib.Path(temporary.name)

    def test_an_entry_with_the_pinned_ref_and_sha_passes(self):
        result = check_pins(self.root, PIN, [entry()])

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_an_entry_with_another_sha_fails(self):
        result = check_pins(self.root, PIN, [entry(sha="0" * 40)])

        self.assertEqual(result.returncode, 1)

    def test_an_entry_with_another_sha_names_both_commits(self):
        result = check_pins(self.root, PIN, [entry(sha="0" * 40)])

        self.assertIn("0" * 40, result.stdout)
        self.assertIn(COMMIT, result.stdout)

    def test_an_entry_with_another_ref_names_both_tags(self):
        result = check_pins(self.root, PIN, [entry(ref="v1.2.2")])

        self.assertIn("v1.2.2", result.stdout)
        self.assertIn("v1.2.3", result.stdout)

    def test_a_pin_with_no_marketplace_entry_names_its_repo(self):
        result = check_pins(self.root, PIN, [entry(url="https://github.com/owner/other.git")])

        self.assertIn("owner/library", result.stdout)


if __name__ == "__main__":
    unittest.main()
