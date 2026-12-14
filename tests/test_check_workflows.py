import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("check_workflows", ROOT / "scripts" / "check-workflows.py")
check_workflows = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_workflows)

SHA = "11d5960a326750d5838078e36cf38b85af677262"
GOOD = f"""name: CI
on:
  pull_request:
permissions:
  contents: read
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@{SHA} # v4.4.0
        with:
          persist-credentials: false
      - uses: ./local-action
"""


class Workflows(unittest.TestCase):
    def test_a_pinned_read_only_workflow_has_no_problems(self):
        self.assertEqual(check_workflows.workflow_problems("ci.yml", GOOD), [])

    def test_an_action_on_a_tag_or_branch_is_named(self):
        text = GOOD.replace(f"actions/checkout@{SHA} # v4.4.0", "actions/checkout@v4") + "      - uses: someone/thing@main\n"
        self.assertEqual(check_workflows.workflow_problems("ci.yml", text), [
            "ci.yml: actions/checkout@v4 is not pinned to a full commit SHA",
            "ci.yml: someone/thing@main is not pinned to a full commit SHA",
        ])

    def test_a_workflow_without_a_permissions_block_is_named(self):
        text = GOOD.replace("permissions:\n  contents: read\n", "")
        self.assertEqual(check_workflows.workflow_problems("ci.yml", text),
                         ["ci.yml: has no top-level permissions block, so its token gets the repo's default rights"])

    def test_pull_request_target_is_named(self):
        text = GOOD.replace("  pull_request:\n", "  pull_request_target:\n")
        self.assertEqual(check_workflows.workflow_problems("ci.yml", text),
                         ["ci.yml: uses pull_request_target, which runs pull request code with the repo's secrets"])

    def test_a_checkout_that_keeps_its_token_is_named(self):
        text = GOOD.replace("        with:\n          persist-credentials: false\n", "")
        self.assertEqual(check_workflows.workflow_problems("ci.yml", text),
                         ["ci.yml: 1 checkout step(s) keep the token on disk; set persist-credentials: false"])


    def test_each_checkout_must_drop_its_own_token(self):
        text = GOOD + "      - uses: actions/checkout@" + SHA + "\n      - uses: ./other-action\n        with:\n          persist-credentials: false\n"
        self.assertEqual(check_workflows.workflow_problems("ci.yml", text),
                         ["ci.yml: 1 checkout step(s) keep the token on disk; set persist-credentials: false"])

    def test_a_quoted_pinned_action_is_read_without_its_quotes(self):
        text = GOOD.replace(f"- uses: actions/checkout@{SHA}", f"- uses: \"actions/checkout@{SHA}\"").replace("- uses: ./local-action", "- uses: './local-action'")
        self.assertEqual(check_workflows.workflow_problems("ci.yml", text), [])

class Dependabot(unittest.TestCase):
    CONFIG = 'version: 2\nupdates:\n  - package-ecosystem: "github-actions"\n    directory: "/"\n  - package-ecosystem: "npm"\n    directory: "/skills/engineering/find-reuse"\n'

    def test_every_skill_lockfile_and_the_actions_are_watched(self):
        self.assertEqual(check_workflows.dependabot_problems(["skills/engineering/find-reuse"], self.CONFIG), [])

    def test_an_unwatched_skill_or_missing_actions_entry_is_named(self):
        config = self.CONFIG.replace('"github-actions"', '"pip"')
        self.assertEqual(check_workflows.dependabot_problems(["skills/engineering/find-reuse", "skills/tools/new-one"], config), [
            "dependabot.yml: does not watch the workflows' actions (package-ecosystem: github-actions)",
            "dependabot.yml: does not watch skills/tools/new-one's lockfile (directory: /skills/tools/new-one)",
        ])

    def test_a_missing_config_is_named(self):
        self.assertEqual(check_workflows.dependabot_problems([], None), [".github/dependabot.yml is missing"])


class ThisRepo(unittest.TestCase):
    def test_this_repo_passes(self):
        self.assertEqual(check_workflows.repo_problems(ROOT), [])


if __name__ == "__main__":
    unittest.main()
