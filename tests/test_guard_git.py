import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
GUARD = ROOT / "hooks" / "guard-git.py"
sys.path.insert(0, str(ROOT / "skills" / "engineering" / "skill-vetting"))
import read_hooks  # noqa: E402


def payload(command, directory):
    return json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(directory)})


EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


def git(directory, *arguments):
    return subprocess.run(["git", "-C", str(directory), *arguments], check=True, capture_output=True, text=True).stdout.strip()


def make_repository(test, branch="feature"):
    directory = tempfile.TemporaryDirectory()
    test.addCleanup(directory.cleanup)
    git(directory.name, "init", "--initial-branch", "main")
    git(directory.name, "checkout", "-B", branch)
    return pathlib.Path(directory.name)


def make_repository_whose_default_branch_is(test, default_branch, branch):
    repository = make_repository(test, branch=branch)
    start = git(repository, "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit-tree", EMPTY_TREE, "-m", "Start")
    git(repository, "update-ref", f"refs/remotes/origin/{default_branch}", start)
    git(repository, "symbolic-ref", "refs/remotes/origin/HEAD", f"refs/remotes/origin/{default_branch}")
    return repository


def make_repository_with_hooks_folder(test):
    repository = make_repository(test)
    (repository / ".githooks").mkdir()
    return repository


def run_guard_in(directory, command):
    return subprocess.run([sys.executable, str(GUARD)], input=payload(command, directory), capture_output=True, text=True)


def run_declared_bash_hook(directory, command):
    declared = json.loads((ROOT / "hooks" / "hooks.json").read_text())
    entry = next(entry for entry in declared["hooks"]["PreToolUse"] if entry["matcher"] == "Bash")
    interpreter, script = read_hooks.script_command(entry["hooks"][0]["command"])
    return subprocess.run([interpreter, str(ROOT / script)], input=payload(command, directory), capture_output=True, text=True)


class GuardTestCase(unittest.TestCase):
    def run_guard(self, command):
        return run_guard_in(make_repository(self), command)


class PluginDeclaration(unittest.TestCase):
    def test_the_plugin_runs_the_guard_before_each_bash_command(self):
        result = run_declared_bash_hook(make_repository(self), "git push --no-verify")

        self.assertEqual(result.returncode, 2)


class GuardGit(GuardTestCase):
    def test_an_ordinary_commit_is_allowed(self):
        result = self.run_guard('git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 0)

    def test_a_commit_that_skips_hooks_is_blocked(self):
        result = self.run_guard('git commit --no-verify -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_the_block_message_says_hooks_are_never_skipped(self):
        result = self.run_guard("git push --no-verify")

        self.assertRegex(result.stderr, r"(?i)never skipped")

    def test_the_block_message_says_to_run_the_failing_check_directly(self):
        result = self.run_guard("git push --no-verify")

        self.assertRegex(result.stderr, r"(?i)failing check directly")

    def test_the_block_message_says_to_fix_the_cause(self):
        result = self.run_guard("git push --no-verify")

        self.assertRegex(result.stderr, r"(?i)fix its cause")

    def test_a_chained_command_that_skips_hooks_is_blocked(self):
        result = self.run_guard("git add . && git -C sub commit --no-verify")

        self.assertEqual(result.returncode, 2)

    def test_a_command_that_only_mentions_the_flag_is_allowed(self):
        result = self.run_guard('echo "git --no-verify is never used here"')

        self.assertEqual(result.returncode, 0)

    def test_a_commit_message_that_starts_with_a_dash_is_allowed(self):
        result = self.run_guard('git commit -m "-nothing changes"')

        self.assertEqual(result.returncode, 0)

    def test_the_short_flag_inside_a_cluster_is_blocked(self):
        result = self.run_guard('git commit -anm "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_dry_run_push_is_allowed(self):
        result = self.run_guard("git push -n origin feature")

        self.assertEqual(result.returncode, 0)

    def test_a_commit_that_skips_hooks_by_the_short_flag_is_blocked(self):
        result = self.run_guard('git commit -n -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_commit_by_an_inline_alias_that_skips_hooks_is_blocked(self):
        result = self.run_guard('git -c alias.save=commit save -n -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_commit_by_a_configured_alias_that_skips_hooks_is_blocked(self):
        repository = make_repository(self)
        git(repository, "config", "alias.save", "commit -n")

        result = run_guard_in(repository, 'git save -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_commit_by_a_shell_alias_that_skips_hooks_is_blocked(self):
        repository = make_repository(self)
        git(repository, "config", "alias.save", "!git commit -n")

        result = run_guard_in(repository, 'git save -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_an_alias_named_for_a_git_command_is_ignored_as_git_ignores_it(self):
        repository = make_repository(self)
        git(repository, "config", "alias.status", "commit -n")

        result = run_guard_in(repository, "git status")

        self.assertEqual(result.returncode, 0)

    def test_a_git_command_whose_quoting_the_guard_cannot_read_is_blocked(self):
        result = self.run_guard("echo 'unclosed\ngit commit -n -m x")

        self.assertEqual(result.returncode, 2)

    def test_the_unreadable_command_block_message_says_to_run_git_on_its_own(self):
        result = self.run_guard("echo 'unclosed\ngit commit -m x")

        self.assertRegex(result.stderr, r"(?i)on its own")

    def test_a_command_with_no_git_whose_quoting_the_guard_cannot_read_is_allowed(self):
        result = self.run_guard("echo 'unclosed")

        self.assertEqual(result.returncode, 0)

    def test_a_flag_that_skips_hooks_after_a_line_continuation_is_blocked(self):
        result = self.run_guard("git commit -m x \\\n-n")

        self.assertEqual(result.returncode, 2)

    def test_a_subcommand_after_a_line_continuation_is_checked(self):
        result = self.run_guard("git \\\n  commit -n -m x")

        self.assertEqual(result.returncode, 2)

    def test_a_commit_that_skips_hooks_in_a_process_substitution_is_blocked(self):
        result = self.run_guard("cat <(git commit -n -m x)")

        self.assertEqual(result.returncode, 2)

    def test_a_hash_after_an_escaped_space_starts_no_comment(self):
        result = self.run_guard("echo a\\ #; git commit -n -m x")

        self.assertEqual(result.returncode, 2)

    def test_a_commit_after_ansi_c_quoting_is_blocked(self):
        result = self.run_guard("echo $'\\''; git commit -n -m x #'")

        self.assertEqual(result.returncode, 2)


class GuardHooksPath(GuardTestCase):
    def test_a_command_that_points_hooks_away_for_one_run_is_blocked(self):
        result = self.run_guard('git -c core.hooksPath=/dev/null commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_command_that_points_hooks_at_the_repository_hooks_folder_for_one_run_is_allowed(self):
        repository = make_repository_with_hooks_folder(self)

        result = run_guard_in(repository, 'git -c core.hooksPath=.githooks commit -m "Add a thing"')

        self.assertEqual(result.returncode, 0)

    def test_setting_hooks_to_point_away_is_blocked(self):
        result = self.run_guard("git config core.hooksPath /dev/null")

        self.assertEqual(result.returncode, 2)

    def test_setting_hooks_to_point_at_the_repository_hooks_folder_is_allowed(self):
        repository = make_repository_with_hooks_folder(self)

        result = run_guard_in(repository, "git config core.hooksPath .githooks")

        self.assertEqual(result.returncode, 0)

    def test_setting_hooks_to_point_away_at_a_named_scope_is_blocked(self):
        result = self.run_guard("git config --file .git/config core.hooksPath /dev/null")

        self.assertEqual(result.returncode, 2)

    def test_unsetting_where_hooks_point_is_blocked(self):
        result = self.run_guard("git config --unset core.hooksPath")

        self.assertEqual(result.returncode, 2)

    def test_unsetting_where_hooks_point_by_the_unset_subcommand_is_blocked(self):
        result = self.run_guard("git config unset core.hooksPath")

        self.assertEqual(result.returncode, 2)

    def test_reading_where_hooks_point_is_allowed(self):
        result = self.run_guard("git config --get core.hooksPath")

        self.assertEqual(result.returncode, 0)

    def test_pointing_hooks_at_an_environment_variable_for_one_run_is_blocked(self):
        result = self.run_guard('HOOKS=/dev/null git --config-env=core.hooksPath=HOOKS commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_pointing_hooks_at_an_environment_variable_by_a_separate_value_is_blocked(self):
        result = self.run_guard('HOOKS=/dev/null git --config-env core.hooksPath=HOOKS commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_pointing_hooks_away_by_numbered_config_variables_is_blocked(self):
        result = self.run_guard('GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_pointing_hooks_away_by_the_config_parameters_variable_is_blocked(self):
        result = self.run_guard("GIT_CONFIG_PARAMETERS=\"'core.hooksPath'='/dev/null'\" git commit -m \"Add a thing\"")

        self.assertEqual(result.returncode, 2)

    def test_an_unrelated_setting_by_numbered_config_variables_is_allowed(self):
        result = self.run_guard('GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=user.name GIT_CONFIG_VALUE_0=Someone git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 0)

    def test_pointing_hooks_away_by_config_variables_exported_earlier_in_the_command_is_blocked(self):
        result = self.run_guard('export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null; git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_pointing_hooks_away_ahead_of_a_shell_alias_is_blocked(self):
        repository = make_repository(self)
        git(repository, "config", "alias.save", "!git commit")

        result = run_guard_in(repository, 'git -c core.hooksPath=/dev/null save -m "Add a thing"')

        self.assertEqual(result.returncode, 2)


class GuardHooksEnvironment(GuardTestCase):
    def test_a_commit_with_husky_turned_off_is_blocked(self):
        result = self.run_guard('HUSKY=0 git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_commit_that_skips_named_pre_commit_hooks_is_blocked(self):
        result = self.run_guard('SKIP=flake8,mypy git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_commit_that_lets_pre_commit_run_without_its_config_is_blocked(self):
        result = self.run_guard('PRE_COMMIT_ALLOW_NO_CONFIG=1 git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_commit_through_env_with_husky_turned_off_is_blocked(self):
        result = self.run_guard('env HUSKY=0 git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_commit_with_an_unrelated_environment_assignment_is_allowed(self):
        result = self.run_guard('GIT_AUTHOR_NAME=Someone git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 0)

    def test_a_commit_after_exporting_husky_turned_off_is_blocked(self):
        result = self.run_guard('export HUSKY=0 && git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_commit_after_assigning_husky_turned_off_is_blocked(self):
        result = self.run_guard('HUSKY=0; git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)


class GuardForcePush(GuardTestCase):
    def test_an_ordinary_push_is_allowed(self):
        result = self.run_guard("git push origin feature")

        self.assertEqual(result.returncode, 0)

    def test_a_push_with_the_long_force_flag_is_blocked(self):
        result = self.run_guard("git push --force origin feature")

        self.assertEqual(result.returncode, 2)

    def test_the_block_message_says_the_user_force_pushes_themselves(self):
        result = self.run_guard("git push --force origin feature")

        self.assertRegex(result.stderr, r"(?i)force-push.*user.*themselves")

    def test_a_push_with_force_with_lease_is_blocked(self):
        result = self.run_guard("git push --force-with-lease origin feature")

        self.assertEqual(result.returncode, 2)

    def test_a_push_with_force_with_lease_and_its_expected_value_is_blocked(self):
        result = self.run_guard("git push --force-with-lease=feature:abc123 origin feature")

        self.assertEqual(result.returncode, 2)

    def test_a_push_with_an_abbreviated_force_with_lease_is_blocked(self):
        result = self.run_guard("git push --force-w origin feature")

        self.assertEqual(result.returncode, 2)

    def test_a_push_with_the_short_force_flag_is_blocked(self):
        result = self.run_guard("git push -f origin feature")

        self.assertEqual(result.returncode, 2)

    def test_the_short_force_flag_inside_a_cluster_is_blocked(self):
        result = self.run_guard("git push -uf origin feature")

        self.assertEqual(result.returncode, 2)

    def test_a_push_option_value_that_starts_with_a_dash_is_allowed(self):
        result = self.run_guard("git push -o -fast-lane origin feature")

        self.assertEqual(result.returncode, 0)

    def test_a_push_with_a_plus_refspec_is_blocked(self):
        result = self.run_guard("git push origin +feature")

        self.assertEqual(result.returncode, 2)

    def test_a_push_option_value_that_starts_with_a_plus_is_allowed(self):
        result = self.run_guard("git push -o +ci origin feature")

        self.assertEqual(result.returncode, 0)

    def test_a_long_push_option_value_that_starts_with_a_plus_is_allowed(self):
        result = self.run_guard("git push --push-option +ci origin feature")

        self.assertEqual(result.returncode, 0)

    def test_a_mirror_push_is_blocked(self):
        result = self.run_guard("git push --mirror origin")

        self.assertEqual(result.returncode, 2)

    def test_the_mirror_push_block_message_says_the_user_force_pushes_themselves(self):
        result = self.run_guard("git push --mirror origin")

        self.assertRegex(result.stderr, r"(?i)force-push.*user.*themselves")

    def test_a_plus_refspec_after_the_double_dash_is_blocked(self):
        result = self.run_guard("git push -- origin +feature")

        self.assertEqual(result.returncode, 2)


class GuardMain(unittest.TestCase):
    def test_a_commit_on_main_is_blocked(self):
        repository = make_repository(self, branch="main")

        result = run_guard_in(repository, 'git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_commit_on_main_in_a_trunk_based_clone_is_allowed(self):
        repository = make_repository(self, branch="main")
        git(repository, "config", "claude.trunkBased", "true")

        result = run_guard_in(repository, 'git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 0)

    def test_the_block_message_names_the_opt_in_command(self):
        repository = make_repository(self, branch="main")

        result = run_guard_in(repository, 'git commit -m "Add a thing"')

        self.assertIn("git config claude.trunkBased true", result.stderr)

    def test_the_block_message_says_to_work_on_a_branch(self):
        repository = make_repository(self, branch="main")

        result = run_guard_in(repository, 'git commit -m "Add a thing"')

        self.assertRegex(result.stderr, r"(?i)work on a branch")

    def test_a_push_without_a_refspec_from_main_is_blocked(self):
        repository = make_repository(self, branch="main")

        result = run_guard_in(repository, "git push")

        self.assertEqual(result.returncode, 2)

    def test_a_push_without_a_refspec_from_another_branch_is_allowed(self):
        result = run_guard_in(make_repository(self), "git push origin")

        self.assertEqual(result.returncode, 0)

    def test_a_commit_after_switching_to_main_in_the_same_command_is_blocked(self):
        result = run_guard_in(make_repository(self), 'git switch main && git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_merge_after_checking_out_main_in_the_same_command_is_blocked(self):
        result = run_guard_in(make_repository(self), "git checkout main && git merge feature")

        self.assertEqual(result.returncode, 2)

    def test_a_commit_after_creating_a_branch_from_main_in_the_same_command_is_allowed(self):
        repository = make_repository(self, branch="main")

        result = run_guard_in(repository, 'git checkout -b another && git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 0)

    def test_a_commit_after_switching_to_the_previous_branch_in_the_same_command_is_blocked(self):
        result = run_guard_in(make_repository(self), 'git switch - && git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_commit_after_checking_out_a_file_from_main_is_allowed(self):
        result = run_guard_in(make_repository(self), 'git checkout main -- notes.md && git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 0)

    def test_a_commit_after_switching_to_main_by_another_path_to_the_same_repository_is_blocked(self):
        result = run_guard_in(make_repository(self), 'git -C . switch main && git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_commit_after_changing_into_a_repository_on_main_is_blocked(self):
        repository_on_main = make_repository(self, branch="main")

        result = run_guard_in(make_repository(self), f'cd {repository_on_main} && git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_change_of_directory_inside_a_subshell_ends_with_it(self):
        repository_on_main = make_repository(self, branch="main")

        result = run_guard_in(repository_on_main, f'(cd {make_repository(self)}) && git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_commit_after_changing_into_a_directory_named_by_a_variable_is_blocked(self):
        result = run_guard_in(make_repository(self), 'cd "$ELSEWHERE" && git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_rebase_that_names_main_from_another_branch_is_blocked(self):
        result = run_guard_in(make_repository(self), "git rebase feature main")

        self.assertEqual(result.returncode, 2)

    def test_a_rebase_onto_another_base_that_names_main_is_blocked(self):
        result = run_guard_in(make_repository(self), "git rebase --onto feature feature main")

        self.assertEqual(result.returncode, 2)

    def test_a_rebase_that_names_another_branch_from_main_is_allowed(self):
        repository = make_repository(self, branch="main")

        result = run_guard_in(repository, "git rebase main feature")

        self.assertEqual(result.returncode, 0)

    def test_a_commit_by_an_inline_alias_on_main_is_blocked(self):
        repository = make_repository(self, branch="main")

        result = run_guard_in(repository, 'git -c alias.save=commit save -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_commit_by_a_configured_alias_on_main_is_blocked(self):
        repository = make_repository(self, branch="main")
        git(repository, "config", "alias.save", "commit")

        result = run_guard_in(repository, 'git save -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_push_on_main_with_its_errors_redirected_is_blocked(self):
        repository = make_repository(self, branch="main")

        result = run_guard_in(repository, "git push 2>&1")

        self.assertEqual(result.returncode, 2)

    def test_a_rebase_on_main_with_its_output_redirected_is_blocked(self):
        repository = make_repository(self, branch="main")

        result = run_guard_in(repository, "git rebase feature > /dev/null")

        self.assertEqual(result.returncode, 2)

    def test_a_commit_after_switching_to_main_with_its_errors_redirected_is_blocked(self):
        result = run_guard_in(make_repository(self), 'git checkout main 2>/dev/null && git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_commit_on_the_line_after_a_change_of_directory_is_blocked(self):
        repository_on_main = make_repository(self, branch="main")

        result = run_guard_in(make_repository(self), f'cd {repository_on_main}\ngit commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_change_of_directory_in_a_heredoc_body_is_not_followed(self):
        repository_on_main = make_repository(self, branch="main")

        result = run_guard_in(repository_on_main, f'cat <<END\ncd {make_repository(self)}\nEND\ngit commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_commit_in_a_quoted_command_substitution_on_main_is_blocked(self):
        repository = make_repository(self, branch="main")

        result = run_guard_in(repository, 'echo "$(git commit -m Add)"')

        self.assertEqual(result.returncode, 2)

    def test_a_commit_in_backticks_on_main_is_blocked(self):
        repository = make_repository(self, branch="main")

        result = run_guard_in(repository, "echo `git commit -m Add`")

        self.assertEqual(result.returncode, 2)

    def test_a_commit_run_by_a_shell_on_main_is_blocked(self):
        repository = make_repository(self, branch="main")

        result = run_guard_in(repository, 'bash -c "git commit -m Add"')

        self.assertEqual(result.returncode, 2)

    def test_a_commit_run_by_eval_after_a_change_of_directory_is_blocked(self):
        repository_on_main = make_repository(self, branch="main")

        result = run_guard_in(make_repository(self), f'eval cd {repository_on_main} && git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_commit_after_changing_directory_inside_braces_is_blocked(self):
        repository_on_main = make_repository(self, branch="main")

        result = run_guard_in(make_repository(self), f'{{ cd {repository_on_main} && git commit -m "Add a thing"; }}')

        self.assertEqual(result.returncode, 2)

    def test_a_commit_after_pushing_into_a_repository_on_main_is_blocked(self):
        repository_on_main = make_repository(self, branch="main")

        result = run_guard_in(make_repository(self), f'pushd {repository_on_main} && git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_change_of_directory_in_a_pipeline_ends_with_it(self):
        repository_on_main = make_repository(self, branch="main")

        result = run_guard_in(repository_on_main, f'cd {make_repository(self)} | true; git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_change_of_directory_in_the_background_ends_with_it(self):
        repository_on_main = make_repository(self, branch="main")

        result = run_guard_in(repository_on_main, f'cd {make_repository(self)} & git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_change_of_directory_in_a_pipelines_last_stage_is_blocked(self):
        repository_on_main = make_repository(self, branch="main")

        result = run_guard_in(make_repository(self), f'true | cd {repository_on_main}; git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_commit_on_the_line_after_a_comment_is_blocked(self):
        repository_on_main = make_repository(self, branch="main")

        result = run_guard_in(make_repository(self), f'cd {repository_on_main} # into main\ngit commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_commit_after_a_tab_stripped_heredoc_on_main_is_blocked(self):
        repository = make_repository(self, branch="main")

        result = run_guard_in(repository, 'cat <<-END\n\ta note\n\tEND\ngit commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_commit_whose_heredoc_message_holds_an_apostrophe_is_allowed(self):
        result = run_guard_in(make_repository(self), "git commit -F - <<'END'\nDon't skip the check\nEND")

        self.assertEqual(result.returncode, 0)

    def test_a_push_to_a_branch_named_by_a_substitution_on_main_is_blocked(self):
        repository = make_repository(self, branch="main")

        result = run_guard_in(repository, "git push -u origin $(git branch --show-current)")

        self.assertEqual(result.returncode, 2)

    def test_a_push_to_a_branch_named_by_a_variable_is_blocked(self):
        result = run_guard_in(make_repository(self), "git push origin $BRANCH")

        self.assertEqual(result.returncode, 2)

    def test_a_push_of_at_from_main_is_blocked(self):
        repository = make_repository(self, branch="main")

        result = run_guard_in(repository, "git push origin @")

        self.assertEqual(result.returncode, 2)

    def test_a_commit_whose_heredoc_message_holds_one_double_quote_is_allowed(self):
        result = run_guard_in(make_repository(self), "git commit -m \"$(cat <<'EOF'\nQuote \" mark\nEOF\n)\"")

        self.assertEqual(result.returncode, 0)

    def test_a_commit_after_switching_to_a_branch_named_by_a_variable_is_blocked(self):
        result = run_guard_in(make_repository(self), 'git switch $BRANCH && git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_commit_in_a_repository_named_by_its_git_folder_is_blocked(self):
        other = make_repository(self)

        result = run_guard_in(make_repository(self), f'git --git-dir={other}/.git --work-tree={other} commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_push_from_a_repository_named_in_the_environment_is_blocked(self):
        other = make_repository(self)

        result = run_guard_in(make_repository(self), f"GIT_DIR={other}/.git git push")

        self.assertEqual(result.returncode, 2)

    def test_reading_a_repository_named_by_its_git_folder_is_allowed(self):
        other = make_repository(self)

        result = run_guard_in(make_repository(self), f"git --git-dir={other}/.git log")

        self.assertEqual(result.returncode, 0)

    def test_the_block_message_for_a_named_git_folder_says_to_use_the_directory_option(self):
        other = make_repository(self)

        result = run_guard_in(make_repository(self), f'git --git-dir={other}/.git commit -m "Add a thing"')

        self.assertIn("-C", result.stderr)

    def test_a_push_of_main_from_another_branch_is_blocked(self):
        result = run_guard_in(make_repository(self), "git push origin main")

        self.assertEqual(result.returncode, 2)

    def test_a_push_of_another_branch_from_main_is_allowed(self):
        repository = make_repository(self, branch="main")

        result = run_guard_in(repository, "git push origin feature")

        self.assertEqual(result.returncode, 0)

    def test_a_push_of_head_to_main_is_blocked(self):
        result = run_guard_in(make_repository(self), "git push origin HEAD:main")

        self.assertEqual(result.returncode, 2)

    def test_a_push_of_main_to_another_branch_is_allowed(self):
        result = run_guard_in(make_repository(self), "git push origin main:feature")

        self.assertEqual(result.returncode, 0)

    def test_a_push_to_the_full_name_of_main_is_blocked(self):
        result = run_guard_in(make_repository(self), "git push origin feature:refs/heads/main")

        self.assertEqual(result.returncode, 2)

    def test_a_push_of_head_from_main_is_blocked(self):
        repository = make_repository(self, branch="main")

        result = run_guard_in(repository, "git push origin HEAD")

        self.assertEqual(result.returncode, 2)

    def test_a_push_of_all_branches_is_blocked(self):
        result = run_guard_in(make_repository(self), "git push --all origin")

        self.assertEqual(result.returncode, 2)

    def test_a_push_of_all_branches_by_the_alias_is_blocked(self):
        result = run_guard_in(make_repository(self), "git push --branches origin")

        self.assertEqual(result.returncode, 2)

    def test_a_push_of_all_branches_in_a_trunk_based_clone_is_allowed(self):
        repository = make_repository(self)
        git(repository, "config", "claude.trunkBased", "true")

        result = run_guard_in(repository, "git push --all origin")

        self.assertEqual(result.returncode, 0)

    def test_a_merge_on_main_is_blocked(self):
        repository = make_repository(self, branch="main")

        result = run_guard_in(repository, "git merge feature")

        self.assertEqual(result.returncode, 2)

    def test_a_cherry_pick_on_main_is_blocked(self):
        repository = make_repository(self, branch="main")

        result = run_guard_in(repository, "git cherry-pick abc123")

        self.assertEqual(result.returncode, 2)

    def test_a_revert_on_main_is_blocked(self):
        repository = make_repository(self, branch="main")

        result = run_guard_in(repository, "git revert abc123")

        self.assertEqual(result.returncode, 2)

    def test_applying_patches_on_main_is_blocked(self):
        repository = make_repository(self, branch="main")

        result = run_guard_in(repository, "git am changes.patch")

        self.assertEqual(result.returncode, 2)

    def test_a_rebase_on_main_is_blocked(self):
        repository = make_repository(self, branch="main")

        result = run_guard_in(repository, "git rebase feature")

        self.assertEqual(result.returncode, 2)

    def test_the_block_message_for_a_merge_on_main_says_to_work_on_a_branch(self):
        repository = make_repository(self, branch="main")

        result = run_guard_in(repository, "git merge feature")

        self.assertRegex(result.stderr, r"(?i)work on a branch")

    def test_a_merge_on_main_in_a_trunk_based_clone_is_allowed(self):
        repository = make_repository(self, branch="main")
        git(repository, "config", "claude.trunkBased", "true")

        result = run_guard_in(repository, "git merge feature")

        self.assertEqual(result.returncode, 0)

    def test_a_merge_on_another_branch_is_allowed(self):
        result = run_guard_in(make_repository(self), "git merge main")

        self.assertEqual(result.returncode, 0)

    def test_a_commit_in_a_repository_named_by_its_path_is_judged_by_that_repository(self):
        repository_on_main = make_repository(self, branch="main")

        result = run_guard_in(make_repository(self), f'git -C {repository_on_main} commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)


class GuardTrunkBasedOptIn(GuardTestCase):
    def test_opting_in_to_trunk_based_work_is_blocked(self):
        result = self.run_guard("git config claude.trunkBased true")

        self.assertEqual(result.returncode, 2)

    def test_opting_in_to_trunk_based_work_at_the_global_scope_is_blocked(self):
        result = self.run_guard("git config --global claude.trunkBased true")

        self.assertEqual(result.returncode, 2)

    def test_the_opt_in_block_message_says_the_user_turns_it_on_themselves(self):
        result = self.run_guard("git config claude.trunkBased true")

        self.assertRegex(result.stderr, r"(?i)user.*themselves")

    def test_the_opt_in_block_message_names_the_opt_in_command(self):
        result = self.run_guard("git config claude.trunkBased true")

        self.assertIn("git config claude.trunkBased true", result.stderr)

    def test_reading_the_opt_in_is_allowed(self):
        result = self.run_guard("git config --type=bool claude.trunkBased")

        self.assertEqual(result.returncode, 0)


class GuardDefaultBranch(unittest.TestCase):
    def test_a_commit_on_the_remote_default_branch_is_blocked(self):
        repository = make_repository_whose_default_branch_is(self, "trunk", branch="trunk")

        result = run_guard_in(repository, 'git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 2)

    def test_a_commit_on_main_is_allowed_when_another_branch_is_the_default(self):
        repository = make_repository_whose_default_branch_is(self, "trunk", branch="main")

        result = run_guard_in(repository, 'git commit -m "Add a thing"')

        self.assertEqual(result.returncode, 0)

    def test_the_block_message_names_the_default_branch(self):
        repository = make_repository_whose_default_branch_is(self, "trunk", branch="trunk")

        result = run_guard_in(repository, 'git commit -m "Add a thing"')

        self.assertRegex(result.stderr, r"\btrunk\b")


if __name__ == "__main__":
    unittest.main()
