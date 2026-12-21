"""Blocks git commands that break the git-workflow skill's mechanical rules.

A Claude Code PreToolUse hook on the Bash tool. It reads the hook's JSON
payload on stdin, finds each git command in tool_input.command, and checks it
against every rule in RULES. The first rule that objects blocks the call: its
message goes to stderr and the script exits 2. Otherwise it exits 0 silently,
leaving the call to the normal permission flow."""
import dataclasses
import json
import os
import shlex
import subprocess
import sys

GLOBAL_OPTIONS_WITH_VALUES = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env"}
COMMIT_FLAGS_WITH_VALUES = "mFcCt"
PUSH_FLAGS_WITH_VALUES = "o"
PUSH_LONG_OPTIONS_WITH_VALUES = {"--push-option", "--repo", "--receive-pack", "--exec", "--recurse-submodules"}
SUBCOMMANDS_THAT_CHANGE_THE_CURRENT_BRANCH = {"commit", "merge", "cherry-pick", "revert", "am", "rebase"}
CONFIG_FLAGS_WITH_VALUES = "f"
CONFIG_LONG_OPTIONS_WITH_VALUES = {"--file", "--blob", "--type", "--default", "--comment", "--value"}
CONFIG_READ_OPTIONS = {"--get", "--get-all", "--get-regexp", "--get-urlmatch", "--get-color", "--get-colorbool", "--list", "-l", "--edit", "-e", "--rename-section", "--remove-section"}
SKIPS_HOOKS_MESSAGE = "Blocked: hooks are never skipped. Run the failing check directly and fix its cause."
FORCE_PUSH_MESSAGE = "Blocked: force-pushing needs the user to do it themselves. Ask them to run the push."
TRUNK_BASED_OPT_IN_MESSAGE = "Blocked: trunk-based work is the user's to turn on. Ask them to run `git config claude.trunkBased true` themselves."
MAIN_BRANCH_MESSAGE = "Blocked: {branch} takes no direct commits, merges, rebases or pushes in this clone. Work on a branch, or, if the repo is trunk-based, ask the user to opt in with `git config claude.trunkBased true`."
UNKNOWN_BRANCH_MESSAGE = "Blocked: this command switches to a branch that can't be named before it runs, then changes it. Run the switch on its own first."
NEW_BRANCH_OPTIONS = {"-b", "-B", "-c", "-C", "--orphan", "--create", "--force-create"}
TRACK_OPTIONS = {"-t", "--track"}
DETACH_OPTIONS = {"-d", "--detach"}
UNKNOWN_BRANCH = "@{-}"
DETACHED = "(detached HEAD)"


@dataclasses.dataclass
class GitCommand:
    subcommand: str
    arguments: list
    directory: str
    configuration: list
    environment: dict
    switched_to: str | None = None


def read_git(directory, *arguments):
    result = subprocess.run(["git", "-C", directory, *arguments], capture_output=True, text=True)
    return result.stdout.strip()


def skips_hooks(git):
    if any(is_no_verify(argument) for argument in git.arguments):
        return SKIPS_HOOKS_MESSAGE
    if git.subcommand == "commit" and "n" in short_flags(git.arguments, COMMIT_FLAGS_WITH_VALUES):
        return SKIPS_HOOKS_MESSAGE
    return None


def is_no_verify(argument):
    return len(argument) >= len("--no-veri") and "--no-verify".startswith(argument)


def short_flags(arguments, flags_with_values):
    flags = ""
    takes_value = False
    for argument in arguments:
        if takes_value:
            takes_value = False
        elif argument == "--":
            break
        elif argument.startswith("-") and not argument.startswith("--"):
            flags += flags_before_value(argument[1:], flags_with_values)
            takes_value = ends_with_flag_that_takes_value(argument, flags_with_values)
    return flags


def flags_before_value(cluster, flags_with_values):
    for index, flag in enumerate(cluster):
        if flag in flags_with_values:
            return cluster[:index + 1]
    return cluster


def ends_with_flag_that_takes_value(argument, flags_with_values):
    return flags_before_value(argument[1:], flags_with_values) == argument[1:] and argument[-1] in flags_with_values


def points_hooks_away(git, read=read_git):
    for key, value in settings_changed(git):
        if key == "core.hookspath" and (value is None or not is_repository_hooks_folder(value, git.directory, read)):
            return SKIPS_HOOKS_MESSAGE
    return None


def settings_changed(git):
    for key, value in git.configuration + list(environment_settings(git.environment)):
        yield key.lower(), value
    if git.subcommand == "config":
        yield from config_written(git.arguments)


def config_written(arguments):
    if any(argument in CONFIG_READ_OPTIONS for argument in arguments):
        return
    positional = positional_arguments(arguments, CONFIG_FLAGS_WITH_VALUES, CONFIG_LONG_OPTIONS_WITH_VALUES)
    unsets = any(argument in ("--unset", "--unset-all") for argument in arguments) or positional[:1] == ["unset"]
    if positional[:1] in (["set"], ["unset"]):
        positional = positional[1:]
    if unsets and positional:
        yield positional[0].lower(), None
    elif len(positional) >= 2:
        yield positional[0].lower(), positional[1]


def environment_settings(environment):
    count = environment.get("GIT_CONFIG_COUNT", "0")
    for number in range(int(count) if count.isdigit() else 0):
        yield environment.get(f"GIT_CONFIG_KEY_{number}", ""), environment.get(f"GIT_CONFIG_VALUE_{number}")
    for parameter in shlex.split(environment.get("GIT_CONFIG_PARAMETERS", "")):
        key, _, value = parameter.partition("=")
        yield key, value


def is_repository_hooks_folder(path, directory, read):
    top_level = os.path.realpath(read(directory, "rev-parse", "--show-toplevel"))
    folder = os.path.realpath(os.path.join(top_level, os.path.expanduser(path)))
    return folder.startswith(top_level + os.sep) and os.path.isdir(folder)


def turns_hooks_off_by_environment(git):
    if any(turns_hooks_off(name, value) for name, value in git.environment.items()):
        return SKIPS_HOOKS_MESSAGE
    return None


def turns_hooks_off(name, value):
    return (name == "HUSKY" and value == "0") or (name in ("SKIP", "PRE_COMMIT_ALLOW_NO_CONFIG") and value != "")


def force_pushes(git):
    if git.subcommand != "push":
        return None
    if any(is_force(argument) or is_mirror(argument) for argument in git.arguments) or "f" in short_flags(git.arguments, PUSH_FLAGS_WITH_VALUES):
        return FORCE_PUSH_MESSAGE
    if any(refspec.startswith("+") for refspec in positional_arguments(git.arguments, PUSH_FLAGS_WITH_VALUES, PUSH_LONG_OPTIONS_WITH_VALUES)):
        return FORCE_PUSH_MESSAGE
    return None


def is_force(argument):
    name = argument.split("=")[0]
    return len(name) >= len("--force") and "--force-with-lease".startswith(name)


def is_mirror(argument):
    return len(argument) >= len("--mi") and "--mirror".startswith(argument)


def positional_arguments(arguments, flags_with_values, long_options_with_values):
    positional = []
    takes_value = False
    for index, argument in enumerate(arguments):
        if takes_value:
            takes_value = False
        elif argument == "--":
            return positional + arguments[index + 1:]
        elif argument.startswith("--"):
            takes_value = argument in long_options_with_values
        elif argument.startswith("-"):
            takes_value = ends_with_flag_that_takes_value(argument, flags_with_values)
        else:
            positional.append(argument)
    return positional


def opts_in_to_trunk_based_work(git):
    if any(key == "claude.trunkbased" and value is not None for key, value in settings_changed(git)):
        return TRUNK_BASED_OPT_IN_MESSAGE
    return None


def changes_main(git, read=read_git):
    if git.subcommand not in SUBCOMMANDS_THAT_CHANGE_THE_CURRENT_BRANCH | {"push"}:
        return None
    if read(git.directory, "config", "--type=bool", "claude.trunkBased") == "true":
        return None
    if git.switched_to == UNKNOWN_BRANCH:
        return UNKNOWN_BRANCH_MESSAGE
    main = default_branch(git.directory, read)
    current_branch = git.switched_to or read(git.directory, "branch", "--show-current")
    if pushes_every_branch(git) or main in branches_changed(git, current_branch):
        return MAIN_BRANCH_MESSAGE.format(branch=main)
    return None


def default_branch(directory, read):
    remote_head = read(directory, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
    return remote_head.removeprefix("origin/") or "main"


def pushes_every_branch(git):
    return git.subcommand == "push" and any(argument in ("--all", "--branches") for argument in git.arguments)


def branches_changed(git, current_branch):
    refspecs = positional_arguments(git.arguments, PUSH_FLAGS_WITH_VALUES, PUSH_LONG_OPTIONS_WITH_VALUES)[1:] if git.subcommand == "push" else []
    destinations = [refspec.split(":")[-1].removeprefix("refs/heads/") for refspec in refspecs] or [current_branch]
    return [current_branch if destination == "HEAD" else destination for destination in destinations]


RULES = [skips_hooks, points_hooks_away, turns_hooks_off_by_environment, force_pushes, opts_in_to_trunk_based_work, changes_main]


def git_commands(command_line, directory):
    """Each git command in order, each knowing the branch an earlier command in the line switched its directory to."""
    switched = {}
    for git in git_commands_as_written(command_line, directory):
        git.switched_to = switched.get(git.directory)
        target = branch_switched_to(git)
        if target:
            switched[git.directory] = target
        yield git


def branch_switched_to(git):
    """The branch a checkout or switch leaves the directory on, UNKNOWN_BRANCH when only running it would tell, or None when it
    switches no branch."""
    if git.subcommand not in ("checkout", "switch") or "--" in git.arguments:
        return None
    for index, argument in enumerate(git.arguments):
        name, equals, value = argument.partition("=")
        if name in NEW_BRANCH_OPTIONS:
            return value if equals else next(iter(git.arguments[index + 1:]), UNKNOWN_BRANCH)
        if argument[:2] in NEW_BRANCH_OPTIONS and not argument.startswith("--") and len(argument) > 2:
            return argument[2:]
    if "-" in git.arguments:
        return UNKNOWN_BRANCH
    if any(argument in DETACH_OPTIONS for argument in git.arguments):
        return DETACHED
    positional = positional_arguments(git.arguments, "bBcC", NEW_BRANCH_OPTIONS)
    if not positional or (git.subcommand == "checkout" and len(positional) > 1):
        return None
    if positional[0].startswith("@{-"):
        return UNKNOWN_BRANCH
    if any(argument.partition("=")[0] in TRACK_OPTIONS for argument in git.arguments):
        return positional[0].split("/", 1)[-1]
    return positional[0]


def git_commands_as_written(command_line, directory):
    lexer = shlex.shlex(command_line, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    segment = []
    for token in lexer:
        if set(token) <= set(";&|()"):
            yield from git_command_in(segment, directory)
            segment = []
        else:
            segment.append(token)
    yield from git_command_in(segment, directory)


def git_command_in(tokens, directory):
    positions = [index for index, token in enumerate(tokens) if token == "git" or token.endswith("/git")]
    if not positions:
        return
    environment = dict(token.split("=", 1) for token in tokens[:positions[0]] if is_assignment(token))
    rest = tokens[positions[0] + 1:]
    configuration = []
    while rest and rest[0].startswith("-"):
        option = rest.pop(0)
        if option in GLOBAL_OPTIONS_WITH_VALUES and rest:
            value = rest.pop(0)
            if option == "-C":
                directory = os.path.join(directory, value)
            if option == "-c":
                key, _, setting = value.partition("=")
                configuration.append((key, setting))
            if option == "--config-env":
                configuration.append((value.partition("=")[0], None))
        elif option.startswith("--config-env="):
            configuration.append((option.removeprefix("--config-env=").partition("=")[0], None))
    if rest:
        yield GitCommand(subcommand=rest[0], arguments=rest[1:], directory=directory, configuration=configuration, environment=environment)


def is_assignment(token):
    name, equals, _ = token.partition("=")
    return bool(equals) and name.isidentifier()


def main():
    payload = json.load(sys.stdin)
    for git in git_commands(payload["tool_input"]["command"], payload["cwd"]):
        for rule in RULES:
            message = rule(git)
            if message:
                print(message, file=sys.stderr)
                return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
