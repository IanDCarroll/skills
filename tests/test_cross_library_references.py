import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cross_library_references  # noqa: E402
import install_skills  # noqa: E402

LOCK = {
    "tdd": {"source": "example/one"},
    "guide": {"source": "example/one"},
    "two-tdd": {"source": "example/two", "skillName": "tdd"},
    "helper": {"source": "example/two"},
}


def targets(installed):
    return [(reference.form, reference.target, reference.target_source) for reference in cross_library_references.references(installed, LOCK)]


class Resolver(unittest.TestCase):
    def test_a_relative_link_resolves_to_the_skill_installed_under_that_name(self):
        installed = {"helper/SKILL.md": "See [tdd](../tdd/SKILL.md).\n"}

        self.assertEqual(targets(installed), [("link", "tdd", "example/one")])

    def test_a_slash_name_resolves_to_the_skill_installed_under_that_name(self):
        installed = {"helper/SKILL.md": "Run `/tdd` first.\n"}

        self.assertEqual(targets(installed), [("slash", "tdd", "example/one")])

    def test_a_bold_skill_name_resolves_to_the_skill_installed_under_that_name(self):
        installed = {"helper/SKILL.md": "See the **tdd** skill.\n"}

        self.assertEqual(targets(installed), [("bold", "tdd", "example/one")])

    def test_a_skill_name_outside_a_reference_form_is_not_a_reference(self):
        installed = {"helper/SKILL.md": "Write the tdd test, then teach it.\n"}

        self.assertEqual(targets(installed), [])

    def test_a_skill_the_lock_does_not_record_is_left_to_the_lock_check(self):
        installed = {"untracked/SKILL.md": "Run `/tdd` first.\n"}

        self.assertEqual(targets(installed), [])

    def test_a_name_no_skill_is_installed_under_is_not_a_reference(self):
        installed = {"helper/SKILL.md": "Call `/users` and `/loop`.\n"}

        self.assertEqual(targets(installed), [])

    def test_a_slash_name_inside_a_path_is_not_a_reference(self):
        installed = {"helper/SKILL.md": "Open `docs/tdd` and `/tdd/notes`.\n"}

        self.assertEqual(targets(installed), [])

    def test_a_link_from_a_nested_file_resolves_from_that_file_s_folder(self):
        installed = {"helper/references/notes.md": "See [tdd](../../tdd/SKILL.md).\n"}

        self.assertEqual(targets(installed), [("link", "tdd", "example/one")])

    def test_a_reference_is_kept_with_its_file_and_line(self):
        installed = {"helper/references/notes.md": "Intro.\n\nRun /tdd.\n"}

        reference = cross_library_references.references(installed, LOCK)[0]

        self.assertEqual((reference.file, reference.line), ("helper/references/notes.md", 3))

    def test_a_reference_is_kept_with_the_source_of_the_skill_it_is_in(self):
        installed = {"helper/SKILL.md": "Run /tdd.\n"}

        self.assertEqual(cross_library_references.references(installed, LOCK)[0].source, "example/two")


HELPER = {"helper/SKILL.md": "Run /tdd.\n", "guide/SKILL.md": "Run /tdd.\n"}
RELEASE = "0123456789abcdef0123456789abcdef01234567"
RUN_TDD_SHA256 = "162bb14001b3dd54621efd4d0ae18762df0d26371f24033d5ab05d38214c0615"


def held(installed, records):
    return [(reference.file, reference.line, reference.target) for reference in cross_library_references.held(cross_library_references.references(installed, LOCK), records)]


def reviewed(**changes):
    return {"file": "helper/SKILL.md", "line": 1, "form": "slash", "target": "tdd", "sha256": RUN_TDD_SHA256, "verdict": "intended", "reason": "the other library's tdd is the one meant"} | changes


class ReviewedRecords(unittest.TestCase):
    def test_a_reference_to_another_library_s_skill_is_held_without_a_record(self):
        self.assertEqual(held(HELPER, []), [("helper/SKILL.md", 1, "tdd")])

    def test_a_reviewed_reference_to_another_library_s_skill_is_not_held(self):
        self.assertEqual(held(HELPER, [reviewed()]), [])

    def test_a_reviewed_reference_whose_line_changed_is_held(self):
        installed = {"helper/SKILL.md": "Run /tdd now.\n"}

        self.assertEqual(held(installed, [reviewed()]), [("helper/SKILL.md", 1, "tdd")])

    def test_a_reviewed_reference_that_moved_to_another_line_is_held(self):
        installed = {"helper/SKILL.md": "Intro.\nRun /tdd.\n"}

        self.assertEqual(held(installed, [reviewed()]), [("helper/SKILL.md", 2, "tdd")])

    def test_a_reference_to_a_skill_of_the_declared_builds_on_base_is_not_held(self):
        installed = {"helper/SKILL.md": '---\nname: helper\nmetadata:\n  builds-on: "example/one: tdd"\n---\nRun /tdd.\n'}

        self.assertEqual(held(installed, []), [])

    def test_a_reference_to_the_base_library_s_skill_the_builds_on_does_not_name_is_held(self):
        installed = {"helper/SKILL.md": '---\nname: helper\nmetadata:\n  builds-on: "example/one: guide"\n---\nRun /tdd.\n'}

        self.assertEqual(held(installed, []), [("helper/SKILL.md", 6, "tdd")])

    def test_a_reference_keeps_the_sha256_of_its_line_without_the_line_break(self):
        self.assertEqual(cross_library_references.references(HELPER, LOCK)[0].sha256, RUN_TDD_SHA256)


class Record(unittest.TestCase):
    def test_a_line_s_references_to_another_library_s_skills_are_recorded_with_the_verdict(self):
        references = cross_library_references.references(HELPER, LOCK)

        recorded = cross_library_references.record(references, "helper/SKILL.md", 1, "intended", "the other library's tdd is the one meant")

        self.assertEqual(recorded, [reviewed()])

    def test_a_line_with_references_only_to_its_own_library_records_nothing(self):
        references = cross_library_references.references(HELPER, LOCK)

        self.assertEqual(cross_library_references.record(references, "guide/SKILL.md", 1, "intended", "a reason"), [])


class Command(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)
        (self.root / "skills-lock.json").write_text(json.dumps({"skills": LOCK}))
        for file, text in HELPER.items():
            (self.root / ".agents" / "skills" / file).parent.mkdir(parents=True)
            (self.root / ".agents" / "skills" / file).write_text(text)

    def run_command(self, *arguments, fetched=None):
        self.urls = []
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            status = cross_library_references.main(list(arguments), self.root, self.fetcher(fetched or {}))
        return status, output.getvalue()

    def fetcher(self, fetched):
        def fetch(url):
            self.urls.append(url)
            return fetched.get(url)
        return fetch

    def released_at(self, commit):
        (self.root / "skills-lock.json").write_text(json.dumps({"skills": LOCK | {"git-workflow": {"source": install_skills.THIS_LIBRARY, "commit": commit}}}))
        return {f"https://raw.githubusercontent.com/{install_skills.THIS_LIBRARY}/{commit}/cross-library-references.json": json.dumps({"reviewed_references": [reviewed()]})}

    def test_an_unreviewed_reference_to_another_library_s_skill_fails_the_check(self):
        status, _ = self.run_command()

        self.assertEqual(status, 1)

    def test_a_failed_check_names_the_reference_s_file_line_form_and_target(self):
        _, output = self.run_command()

        self.assertIn("helper/SKILL.md:1 slash tdd", output)

    def test_a_failed_check_gives_the_record_command_for_the_reference_s_file_and_line(self):
        _, output = self.run_command()

        self.assertIn("record helper/SKILL.md 1", output)

    def test_a_failed_check_gives_the_record_command_by_the_script_s_absolute_path(self):
        _, output = self.run_command()

        self.assertIn(f"python3 {ROOT / 'scripts' / 'cross_library_references.py'} record", output)

    def test_a_recorded_reference_passes_the_check(self):
        self.run_command("record", "helper/SKILL.md", "1", "--verdict", "intended", "--reason", "the other library's tdd is the one meant")

        status, _ = self.run_command()

        self.assertEqual(status, 0)

    def test_a_record_keeps_the_verdict_in_the_records_file(self):
        self.run_command("record", "helper/SKILL.md", "1", "--verdict", "intended", "--reason", "the other library's tdd is the one meant")

        records = json.loads((self.root / "cross-library-references.json").read_text())

        self.assertEqual(records, {"reviewed_references": [reviewed()]})

    def test_a_record_never_keeps_the_line_s_text(self):
        self.run_command("record", "helper/SKILL.md", "1", "--verdict", "intended", "--reason", "a reason")

        self.assertNotIn("Run /tdd", (self.root / "cross-library-references.json").read_text())

    def test_a_line_with_no_reference_to_another_library_is_refused(self):
        with self.assertRaises(SystemExit) as refused:
            self.run_command("record", "guide/SKILL.md", "1", "--verdict", "intended", "--reason", "a reason")

        self.assertIn("no reference to another library", str(refused.exception))

    def test_a_reference_reviewed_at_the_release_commit_passes_the_check(self):
        fetched = self.released_at(RELEASE)

        status, _ = self.run_command(fetched=fetched)

        self.assertEqual(status, 0)

    def test_a_check_in_this_repo_fetches_nothing(self):
        self.released_at(RELEASE)

        with mock.patch.object(install_skills, "THIS_REPO", self.root):
            self.run_command()

        self.assertEqual(self.urls, [])
