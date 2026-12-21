import json
import pathlib
import shutil
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
VET_SCRIPT = ROOT / "scripts" / "vet-locked-libraries.sh"
COMMIT = "0123456789abcdef0123456789abcdef01234567"
STUB = """import sys
print("{name}", *sys.argv[1:])
"""


class LockedLibrariesRepo:
    def __init__(self, folder, sources):
        self.root = pathlib.Path(folder).resolve()
        (self.root / "scripts").mkdir()
        shutil.copy(VET_SCRIPT, self.root / "scripts")
        skill = self.root / "skills" / "engineering" / "skill-vetting"
        skill.mkdir(parents=True)
        (skill / "vetting.py").write_text(STUB.format(name="vetting"))
        (skill / "provenance.py").write_text(STUB.format(name="provenance"))
        (skill / "reviewed.json").write_text(json.dumps({"libraries": []}))
        (self.root / ".claude-plugin").mkdir()
        (self.root / ".claude-plugin" / "plugin.json").write_text(json.dumps({"repository": "https://github.com/example/own-skills"}))
        lock = {"skills": {source: {"source": source, "commit": COMMIT} for source in sources}}
        (self.root / "skills-lock.json").write_text(json.dumps(lock))

    def vet(self):
        return subprocess.run(["bash", str(self.root / "scripts" / "vet-locked-libraries.sh")], cwd=self.root, capture_output=True, text=True)


def vet_locked(sources):
    with tempfile.TemporaryDirectory() as folder:
        return LockedLibrariesRepo(folder, sources).vet()


class VetLockedLibraries(unittest.TestCase):
    def test_another_library_is_vetted_at_its_locked_commit(self):
        result = vet_locked(["example/other-skills"])

        self.assertIn(f"vetting example/other-skills {COMMIT}", result.stdout)

    def test_this_repo_s_own_library_is_not_vetted_as_untrusted(self):
        result = vet_locked(["example/own-skills", "example/other-skills"])

        self.assertNotIn("vetting example/own-skills", result.stdout)

    def test_skipping_this_repo_s_own_library_names_ci_s_own_library_job(self):
        result = vet_locked(["example/own-skills"])

        self.assertIn("own-library", result.stdout)


if __name__ == "__main__":
    unittest.main()
