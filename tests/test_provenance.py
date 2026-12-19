import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("provenance", ROOT / "skills" / "engineering" / "skill-vetting" / "provenance.py")
provenance = importlib.util.module_from_spec(spec)
spec.loader.exec_module(provenance)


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


if __name__ == "__main__":
    unittest.main()
