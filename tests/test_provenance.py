import contextlib
import io
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "engineering" / "skill-vetting"))
import provenance  # noqa: E402


EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


def git(directory, *arguments):
    return subprocess.run(["git", "-C", str(directory), *arguments], check=True, capture_output=True, text=True).stdout.strip()


def commit(directory, message, *parents):
    parent_arguments = [argument for parent in parents for argument in ("-p", parent)]
    identity = ["-c", "user.name=Test", "-c", "user.email=test@example.com"]
    return git(directory, *identity, "commit-tree", EMPTY_TREE, *parent_arguments, "-m", message)


def temporary_directory(test):
    directory = tempfile.TemporaryDirectory()
    test.addCleanup(directory.cleanup)
    return pathlib.Path(directory.name)


def make_upstream(test):
    """An upstream repo with two commits on main, one only on a side branch,
    and one only on a release tag."""
    upstream = temporary_directory(test)
    git(upstream, "init", "--quiet", "--initial-branch", "main")
    release = commit(upstream, "Release")
    latest = commit(upstream, "Latest", release)
    side = commit(upstream, "Side", release)
    git(upstream, "update-ref", "refs/heads/main", latest)
    git(upstream, "update-ref", "refs/heads/side", side)
    hotfix = commit(upstream, "Hotfix", release)
    git(upstream, "tag", "v1.0.1", hotfix)
    return upstream, {"release": release, "latest": latest, "side": side, "hotfix": hotfix}


def repo_answer(full_name, fork=False):
    answer = {"full_name": full_name, "owner": {"login": full_name.split("/")[0]}, "fork": fork, "default_branch": "main"}
    if fork:
        answer["parent"] = {"full_name": "upstream/skills"}
    return answer


class RepoCheck(unittest.TestCase):
    def test_a_source_repo_owned_by_the_maintainer_passes(self):
        answer = repo_answer("example/skills")

        result = provenance.check_repo(answer, "example/skills", "example")

        self.assertTrue(result.passed)

    def test_a_fork_fails(self):
        answer = repo_answer("example/skills", fork=True)

        result = provenance.check_repo(answer, "example/skills", "example")

        self.assertIn("fork", result.message)

    def test_a_declared_fork_passes(self):
        answer = repo_answer("example/skills", fork=True)

        result = provenance.check_repo(answer, "example/skills", "example", declared_fork=True)

        self.assertTrue(result.passed)

    def test_a_declared_fork_s_result_names_its_parent(self):
        answer = repo_answer("example/skills", fork=True)

        result = provenance.check_repo(answer, "example/skills", "example", declared_fork=True)

        self.assertIn("upstream/skills", result.message)

    def test_a_declared_fork_owned_by_a_near_miss_name_fails(self):
        answer = repo_answer("examp1e/skills", fork=True)

        result = provenance.check_repo(answer, "examp1e/skills", "example", declared_fork=True)

        self.assertFalse(result.passed)

    def test_an_owner_name_close_to_the_maintainer_fails(self):
        answer = repo_answer("examp1e/skills")

        result = provenance.check_repo(answer, "examp1e/skills", "example")

        self.assertFalse(result.passed)

    def test_a_repo_the_code_host_answers_under_another_name_fails(self):
        answer = repo_answer("example/skills-renamed")

        result = provenance.check_repo(answer, "example/skills", "example")

        self.assertFalse(result.passed)


class AncestryCheck(unittest.TestCase):
    def setUp(self):
        upstream, self.commits = make_upstream(self)
        self.clone = provenance.fresh_clone(str(upstream), temporary_directory(self) / "clone")

    def test_a_commit_on_a_release_tag_passes(self):
        result = provenance.check_ancestry(self.clone, self.commits["hotfix"], "main")

        self.assertTrue(result.passed)

    def test_a_commit_on_the_default_branch_passes(self):
        result = provenance.check_ancestry(self.clone, self.commits["latest"], "main")

        self.assertTrue(result.passed)

    def test_a_commit_only_on_another_branch_fails(self):
        result = provenance.check_ancestry(self.clone, self.commits["side"], "main")

        self.assertFalse(result.passed)

    def test_a_commit_on_no_branch_or_tag_fails_as_an_imposter(self):
        imposter = commit(self.clone, "Imposter", self.commits["release"])

        result = provenance.check_ancestry(self.clone, imposter, "main")

        self.assertIn("imposter", result.message)

    def test_a_commit_missing_from_the_clone_fails_as_an_imposter(self):
        result = provenance.check_ancestry(self.clone, "0" * 40, "main")

        self.assertIn("imposter", result.message)


def tag_lines(tags):
    return "".join(f"{sha}\trefs/tags/{name}\n" for name, sha in tags.items())


class NewerReleaseTags(unittest.TestCase):
    def test_the_tags_after_the_locked_commit_s_tag_are_newer(self):
        listing = tag_lines({"v1.0.0": "a" * 40, "v1.1.0": "b" * 40, "v1.2.0": "c" * 40})

        newer = provenance.newer_release_tags("b" * 40, listing)

        self.assertEqual(newer, ["v1.2.0"])

    def test_an_annotated_tag_is_matched_by_its_peeled_commit(self):
        listing = tag_lines({"v1.0.0": "1" * 40, "v1.0.0^{}": "a" * 40, "v1.1.0": "2" * 40, "v1.1.0^{}": "b" * 40})

        newer = provenance.newer_release_tags("a" * 40, listing)

        self.assertEqual(newer, ["v1.1.0"])

    def test_tags_are_ordered_by_version_number_not_by_name(self):
        listing = tag_lines({"v2.13.0": "c" * 40, "v2.5.0": "a" * 40, "v2.9.0": "b" * 40})

        newer = provenance.newer_release_tags("b" * 40, listing)

        self.assertEqual(newer, ["v2.13.0"])

    def test_a_tag_named_for_its_package_is_ordered_by_its_version_number(self):
        listing = tag_lines({"skills@1.0.0": "a" * 40, "v1.1.0": "b" * 40, "skills@1.2.0": "c" * 40})

        newer = provenance.newer_release_tags("b" * 40, listing)

        self.assertEqual(newer, ["skills@1.2.0"])

    def test_a_tag_with_no_version_number_is_no_release_tag(self):
        listing = tag_lines({"v1.0.0": "a" * 40, "latest": "c" * 40, "v1.1.0": "b" * 40})

        newer = provenance.newer_release_tags("a" * 40, listing)

        self.assertEqual(newer, ["v1.1.0"])

    def test_a_pre_release_tag_is_no_release_tag(self):
        listing = tag_lines({"v1.0.0-rc.5": "c" * 40, "v2.0.0": "a" * 40, "v3.0.0-beta.1": "d" * 40, "v3.0.0rc1": "e" * 40})

        newer = provenance.newer_release_tags("a" * 40, listing)

        self.assertEqual(newer, [])

    def test_a_pre_release_numbered_after_a_hyphen_is_no_release_tag(self):
        listing = tag_lines({"v2.0.0": "a" * 40, "v3.0.0-rc-1": "b" * 40, "v3.0.0-beta-3.1": "c" * 40})

        newer = provenance.newer_release_tags("a" * 40, listing)

        self.assertEqual(newer, [])

    def test_a_date_stamped_tag_is_no_release_tag(self):
        listing = tag_lines({"v2.0.0": "a" * 40, "nightly-20241201": "b" * 40})

        newer = provenance.newer_release_tags("a" * 40, listing)

        self.assertEqual(newer, [])

    def test_a_tag_whose_version_follows_a_hyphen_is_a_release_tag(self):
        listing = tag_lines({"release-1.0": "a" * 40, "release-1.1": "b" * 40})

        newer = provenance.newer_release_tags("a" * 40, listing)

        self.assertEqual(newer, ["release-1.1"])

    def test_a_commit_on_no_tag_has_no_newer_tags_to_list(self):
        listing = tag_lines({"v1.0.0": "a" * 40, "v1.1.0": "b" * 40})

        newer = provenance.newer_release_tags("c" * 40, listing)

        self.assertIsNone(newer)


def commit_answer(verified, committer_login, reason="valid"):
    return {"commit": {"verification": {"verified": verified, "reason": reason}}, "committer": {"login": committer_login}}


class SignatureRecord(unittest.TestCase):
    def test_an_unsigned_commit_still_passes(self):
        answer = commit_answer(False, "example", reason="unsigned")

        result = provenance.record_signature(answer)

        self.assertTrue(result.passed)

    def test_an_unsigned_commit_is_recorded_as_unsigned(self):
        answer = commit_answer(False, "example", reason="unsigned")

        result = provenance.record_signature(answer)

        self.assertIn("unsigned", result.message)

    def test_a_commit_signed_by_the_web_flow_key_is_recorded_as_the_code_host_s_key(self):
        answer = commit_answer(True, "web-flow")

        result = provenance.record_signature(answer)

        self.assertIn("web-flow", result.message)

    def test_a_commit_signed_by_its_committer_is_recorded_with_their_name(self):
        answer = commit_answer(True, "example")

        result = provenance.record_signature(answer)

        self.assertIn("'example'", result.message)


class StubHost:
    def __init__(self, upstream, repo, fork=False, listing=""):
        self.upstream = upstream
        self.answer = repo_answer(repo, fork)
        self.listing = listing

    def repo(self, name):
        return self.answer

    def commit(self, name, sha):
        return commit_answer(False, "example", reason="unsigned")

    def clone_url(self, name):
        return str(self.upstream)

    def tags(self, name):
        return self.listing


class RunChecks(unittest.TestCase):
    def setUp(self):
        self.upstream, self.commits = make_upstream(self)

    def run_checks(self, host, repo, commit, **options):
        return provenance.run_checks(host, repo, commit, temporary_directory(self), **options)

    def test_a_library_from_its_maintainer_passes_steps_two_to_four(self):
        host = StubHost(self.upstream, "example/skills")

        results = self.run_checks(host, "example/skills", self.commits["latest"], maintainer="example")

        self.assertEqual([(result.check, result.passed) for result in results], [("repo", True), ("ancestry", True), ("signature", True)])

    def test_the_repo_owner_is_the_maintainer_when_none_is_named(self):
        host = StubHost(self.upstream, "repackager/skills")

        results = self.run_checks(host, "repackager/skills", self.commits["latest"])

        self.assertTrue(results[0].passed)

    def test_a_failed_repo_check_stops_the_run(self):
        host = StubHost(self.upstream, "examp1e/skills")

        results = self.run_checks(host, "examp1e/skills", self.commits["latest"], maintainer="example")

        self.assertEqual([result.check for result in results], ["repo"])

    def test_an_imposter_commit_stops_the_run(self):
        host = StubHost(self.upstream, "example/skills")

        results = self.run_checks(host, "example/skills", "0" * 40, maintainer="example")

        self.assertEqual([result.check for result in results], ["repo", "ancestry"])

    def test_a_marketplace_s_commit_gets_its_own_ancestry_and_signature_checks(self):
        host = StubHost(self.upstream, "example/skills")

        results = self.run_checks(host, "example/skills", self.commits["latest"], marketplace_commit=self.commits["hotfix"])

        self.assertEqual([result.check for result in results[3:]], ["marketplace ancestry", "marketplace signature"])

    def test_a_marketplace_s_imposter_commit_fails(self):
        host = StubHost(self.upstream, "example/skills")

        results = self.run_checks(host, "example/skills", self.commits["latest"], marketplace_commit="0" * 40)

        self.assertFalse(results[-1].passed)


def make_upstream_with_files(test, files):
    upstream = temporary_directory(test)
    git(upstream, "init", "--quiet", "--initial-branch", "main")
    for name, contents in files.items():
        (upstream / name).parent.mkdir(parents=True, exist_ok=True)
        (upstream / name).write_bytes(contents) if isinstance(contents, bytes) else (upstream / name).write_text(contents)
    git(upstream, "add", ".")
    git(upstream, "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "--quiet", "-m", "Release")
    return upstream, git(upstream, "rev-parse", "HEAD")


def install(test, files):
    installed = temporary_directory(test)
    for name, text in files.items():
        (installed / name).parent.mkdir(parents=True, exist_ok=True)
        (installed / name).write_text(text)
    return installed


UPSTREAM_FILES = {"skills/a/SKILL.md": "a\n", "README.md": "readme\n"}


class InstalledCopyComparison(unittest.TestCase):
    def compare(self, installed_files):
        upstream, release = make_upstream_with_files(self, UPSTREAM_FILES)
        host = StubHost(upstream, "example/skills")
        installed = install(self, installed_files)
        return provenance.compare_installed(host, "example/skills", release, installed, temporary_directory(self))

    def test_an_identical_copy_passes(self):
        result = self.compare(UPSTREAM_FILES)

        self.assertTrue(result.passed)

    def test_a_changed_file_is_reported_by_its_path(self):
        result = self.compare({**UPSTREAM_FILES, "skills/a/SKILL.md": "changed\n"})

        self.assertIn("skills/a/SKILL.md", result.message)

    def test_a_file_only_in_the_installed_copy_is_reported(self):
        result = self.compare({**UPSTREAM_FILES, "extra.sh": "echo\n"})

        self.assertIn("extra.sh", result.message)

    def test_a_file_missing_from_the_installed_copy_is_reported(self):
        result = self.compare({"README.md": "readme\n"})

        self.assertIn("skills/a/SKILL.md", result.message)

    def test_any_difference_fails(self):
        result = self.compare({"README.md": "readme\n"})

        self.assertFalse(result.passed)


def run_command(host, *arguments):
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        status = provenance.main(list(arguments), host)
    return status, output.getvalue()


class CheckCommand(unittest.TestCase):
    def setUp(self):
        self.upstream, self.commits = make_upstream(self)

    def test_a_passing_library_exits_zero(self):
        host = StubHost(self.upstream, "example/skills")

        status, _ = run_command(host, "check", "example/skills", self.commits["latest"])

        self.assertEqual(status, 0)

    def test_a_passing_library_is_reported_approved_with_its_commit(self):
        host = StubHost(self.upstream, "example/skills")

        _, output = run_command(host, "check", "example/skills", self.commits["latest"])

        self.assertIn(f"APPROVED example/skills {self.commits['latest']}", output)

    def test_each_check_s_result_is_reported(self):
        host = StubHost(self.upstream, "example/skills")

        _, output = run_command(host, "check", "example/skills", self.commits["latest"], "--marketplace-commit", self.commits["hotfix"])

        self.assertEqual(output.count("PASS"), 5)

    def test_a_fork_passes_when_declared(self):
        host = StubHost(self.upstream, "example/skills", fork=True)

        status, _ = run_command(host, "check", "example/skills", self.commits["latest"], "--declared-fork")

        self.assertEqual(status, 0)

    def test_a_fork_fails_when_not_declared(self):
        host = StubHost(self.upstream, "example/skills", fork=True)

        status, _ = run_command(host, "check", "example/skills", self.commits["latest"])

        self.assertEqual(status, 1)

    def test_a_failing_library_exits_non_zero(self):
        host = StubHost(self.upstream, "examp1e/skills")

        status, _ = run_command(host, "check", "examp1e/skills", self.commits["latest"], "--maintainer", "example")

        self.assertEqual(status, 1)

    def test_a_failing_library_is_reported_as_not_ready_to_vet(self):
        host = StubHost(self.upstream, "examp1e/skills")

        _, output = run_command(host, "check", "examp1e/skills", self.commits["latest"], "--maintainer", "example")

        self.assertIn("do not vet", output)


class CompareCommand(unittest.TestCase):
    def test_a_differing_installed_copy_exits_non_zero(self):
        upstream, release = make_upstream_with_files(self, UPSTREAM_FILES)
        installed = install(self, {"README.md": "readme\n"})

        status, _ = run_command(StubHost(upstream, "example/skills"), "compare", "example/skills", release, str(installed))

        self.assertEqual(status, 1)

    def test_a_matching_installed_copy_exits_zero(self):
        upstream, release = make_upstream_with_files(self, UPSTREAM_FILES)
        installed = install(self, UPSTREAM_FILES)

        status, _ = run_command(StubHost(upstream, "example/skills"), "compare", "example/skills", release, str(installed))

        self.assertEqual(status, 0)


class ReleasesCommand(unittest.TestCase):
    def test_a_newer_release_is_reported_with_the_source_the_locked_commit_and_the_tag(self):
        host = StubHost(None, "example/skills", listing=tag_lines({"v1.0.0": "a" * 40, "v1.1.0": "b" * 40}))

        _, output = run_command(host, "releases", "example/skills", "a" * 40)

        self.assertIn(f"example/skills {'a' * 40}: v1.1.0", output)

    def test_a_newer_release_exits_zero(self):
        host = StubHost(None, "example/skills", listing=tag_lines({"v1.0.0": "a" * 40, "v1.1.0": "b" * 40}))

        status, _ = run_command(host, "releases", "example/skills", "a" * 40)

        self.assertEqual(status, 0)

    def test_a_commit_on_the_newest_release_is_reported_as_having_none_newer(self):
        host = StubHost(None, "example/skills", listing=tag_lines({"v1.0.0": "a" * 40, "v1.1.0": "b" * 40}))

        _, output = run_command(host, "releases", "example/skills", "b" * 40)

        self.assertIn(f"NO NEWER RELEASE example/skills {'b' * 40}", output)

    def test_a_commit_on_no_tag_is_reported_with_the_source_the_commit_and_the_newest_tag(self):
        host = StubHost(None, "example/skills", listing=tag_lines({"v1.0.0": "a" * 40, "v1.1.0": "b" * 40}))

        _, output = run_command(host, "releases", "example/skills", "c" * 40)

        self.assertRegex(output, f"ON NO TAG example/skills {'c' * 40}.*v1.1.0")

    def test_a_commit_on_no_tag_exits_zero(self):
        host = StubHost(None, "example/skills", listing=tag_lines({"v1.0.0": "a" * 40, "v1.1.0": "b" * 40}))

        status, _ = run_command(host, "releases", "example/skills", "c" * 40)

        self.assertEqual(status, 0)

    def test_a_repo_with_no_tags_is_reported_as_having_no_release_tags(self):
        host = StubHost(None, "example/skills", listing="")

        _, output = run_command(host, "releases", "example/skills", "c" * 40)

        self.assertRegex(output, f"ON NO TAG example/skills {'c' * 40}.*no release tags")


if __name__ == "__main__":
    unittest.main()
