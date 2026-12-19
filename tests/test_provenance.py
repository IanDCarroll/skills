import importlib.util
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("provenance", ROOT / "skills" / "engineering" / "skill-vetting" / "provenance.py")
provenance = importlib.util.module_from_spec(spec)
spec.loader.exec_module(provenance)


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
    return {"full_name": full_name, "owner": {"login": full_name.split("/")[0]}, "fork": fork, "default_branch": "main"}


class RepoCheck(unittest.TestCase):
    def test_a_source_repo_owned_by_the_maintainer_passes(self):
        answer = repo_answer("example/skills")

        result = provenance.check_repo(answer, "example/skills", "example")

        self.assertTrue(result.passed)

    def test_a_fork_fails(self):
        answer = repo_answer("example/skills", fork=True)

        result = provenance.check_repo(answer, "example/skills", "example")

        self.assertIn("fork", result.message)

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


if __name__ == "__main__":
    unittest.main()
