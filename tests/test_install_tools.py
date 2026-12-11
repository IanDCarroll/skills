import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
INSTALL = ROOT / "skills" / "tools" / "optional-tools" / "install.sh"
DETECT = ROOT / "skills" / "tools" / "optional-tools" / "detect.sh"
INSTALL_ALL = ROOT / "scripts" / "install-tools.sh"

FAKE_NPM = """#!/usr/bin/env bash
echo "$PWD $*" >> "$NPM_LOG"
mkdir -p node_modules/.bin
exit "${NPM_EXIT:-0}"
"""


class InstallTools(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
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
                         [str(target), "ci", "--ignore-scripts", "--no-audit", "--no-fund", "--engine-strict",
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


    def a_skill(self, lock_text):
        skill = self.tmp / "skills" / "some-skill"
        skill.mkdir(parents=True, exist_ok=True)
        (skill / "package.json").write_text("{}")
        (skill / "package-lock.json").write_text(lock_text)
        return skill

    def test_detect_finds_nothing_before_an_install(self):
        result = self.run_script(DETECT, self.a_skill("v1"))
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_detect_prints_the_bin_folder_after_an_install(self):
        skill = self.a_skill("v1")
        self.assertEqual(self.run_script(INSTALL, skill).returncode, 0)
        result = self.run_script(DETECT, skill)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), str(self.tmp / "tools" / "some-skill" / "node_modules" / ".bin"))

    def test_detect_finds_nothing_once_the_skills_pins_change(self):
        skill = self.a_skill("v1")
        self.run_script(INSTALL, skill)
        self.a_skill("v2")
        self.assertNotEqual(self.run_script(DETECT, skill).returncode, 0)

    def test_detect_finds_nothing_after_a_failed_install(self):
        skill = self.a_skill("v1")
        self.run_script(INSTALL, skill)
        self.env["NPM_EXIT"] = "1"
        self.assertNotEqual(self.run_script(INSTALL, skill).returncode, 0)
        self.assertNotEqual(self.run_script(DETECT, skill).returncode, 0)

    def test_install_all_stops_when_an_install_fails(self):
        self.env["NPM_EXIT"] = "1"
        self.assertNotEqual(self.run_script(INSTALL_ALL).returncode, 0)


if __name__ == "__main__":
    unittest.main()
