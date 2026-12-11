import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
INSTALL = ROOT / "skills" / "tools" / "optional-tools" / "install.sh"
INSTALL_ALL = ROOT / "scripts" / "install-tools.sh"

FAKE_NPM = """#!/usr/bin/env bash
echo "$PWD $*" >> "$NPM_LOG"
mkdir -p node_modules/.bin
"""


class InstallTools(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        npm = bin_dir / "npm"
        npm.write_text(FAKE_NPM)
        npm.chmod(0o755)
        self.log = self.tmp / "npm.log"
        self.env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}",
                    "NPM_LOG": str(self.log), "IANDCARROLL_SKILLS_TOOLS": str(self.tmp / "tools")}

    def run_script(self, *args):
        return subprocess.run(["bash", *map(str, args)], env=self.env, capture_output=True, text=True)

    def test_installs_a_skills_lockfile_into_its_own_tools_folder_from_the_public_registry(self):
        result = self.run_script(INSTALL, ROOT / "skills" / "engineering" / "find-reuse")
        self.assertEqual(result.returncode, 0, result.stderr)
        target = self.tmp / "tools" / "find-reuse"
        self.assertTrue((target / "package-lock.json").exists())
        self.assertEqual(self.log.read_text().split(),
                         [str(target), "ci", "--ignore-scripts", "--no-audit", "--no-fund",
                          "--registry=https://registry.npmjs.org"])
        self.assertEqual(result.stdout.strip(), str(target / "node_modules" / ".bin"))

    def test_a_skill_without_a_lockfile_is_refused(self):
        result = self.run_script(INSTALL, ROOT / "skills" / "tools" / "optional-tools")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no package-lock.json", result.stderr)
        self.assertFalse(self.log.exists())

    def test_install_all_covers_every_skill_with_a_lockfile(self):
        result = self.run_script(INSTALL_ALL)
        self.assertEqual(result.returncode, 0, result.stderr)
        installed = sorted(line.split()[0] for line in self.log.read_text().splitlines())
        expected = sorted(str(self.tmp / "tools" / p.parent.name)
                          for p in (ROOT / "skills").rglob("package-lock.json") if "node_modules" not in p.parts)
        self.assertEqual(installed, expected)


if __name__ == "__main__":
    unittest.main()
