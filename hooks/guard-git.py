"""Blocks git commands that break the git-workflow skill's mechanical rules.

A Claude Code PreToolUse hook on the Bash tool. It reads the hook's JSON
payload on stdin, finds each git command in tool_input.command, and checks it
against every rule in RULES. The first rule that objects blocks the call: its
message goes to stderr and the script exits 2. Otherwise it exits 0 silently,
leaving the call to the normal permission flow."""
import dataclasses
import json
import shlex
import sys

GLOBAL_OPTIONS_WITH_VALUES = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env"}
COMMIT_FLAGS_WITH_VALUES = "mFcCt"
PUSH_FLAGS_WITH_VALUES = "o"
PUSH_LONG_OPTIONS_WITH_VALUES = {"--push-option", "--repo", "--receive-pack", "--exec", "--recurse-submodules"}


@dataclasses.dataclass
class GitCommand:
    subcommand: str
    arguments: list


def skips_hooks(git):
    if any(is_no_verify(argument) for argument in git.arguments):
        return "Blocked: hooks are never skipped. Run the failing check directly and fix its cause."
    if git.subcommand == "commit" and "n" in short_flags(git.arguments, COMMIT_FLAGS_WITH_VALUES):
        return "Blocked: hooks are never skipped. Run the failing check directly and fix its cause."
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
            cluster = flags_before_value(argument[1:], flags_with_values)
            flags += cluster
            takes_value = cluster == argument[1:] and cluster[-1:] in flags_with_values
    return flags


def flags_before_value(cluster, flags_with_values):
    for index, flag in enumerate(cluster):
        if flag in flags_with_values:
            return cluster[:index + 1]
    return cluster


def force_pushes(git):
    if git.subcommand != "push":
        return None
    if any(is_force(argument) for argument in git.arguments) or "f" in short_flags(git.arguments, PUSH_FLAGS_WITH_VALUES):
        return "Blocked: force-pushing needs the user to do it themselves. Ask them to run the push."
    if any(refspec.startswith("+") for refspec in positional_arguments(git.arguments)):
        return "Blocked: force-pushing needs the user to do it themselves. Ask them to run the push."
    return None


def is_force(argument):
    name = argument.split("=")[0]
    return len(name) >= len("--force") and "--force-with-lease".startswith(name)



def positional_arguments(arguments):
    positional = []
    takes_value = False
    for index, argument in enumerate(arguments):
        if takes_value:
            takes_value = False
        elif argument == "--":
            return positional + arguments[index + 1:]
        elif argument.startswith("--"):
            takes_value = argument in PUSH_LONG_OPTIONS_WITH_VALUES
        elif argument.startswith("-"):
            cluster = flags_before_value(argument[1:], PUSH_FLAGS_WITH_VALUES)
            takes_value = cluster == argument[1:] and cluster[-1:] in PUSH_FLAGS_WITH_VALUES
        else:
            positional.append(argument)
    return positional


RULES = [skips_hooks, force_pushes]


def git_commands(command_line):
    lexer = shlex.shlex(command_line, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    segment = []
    for token in lexer:
        if set(token) <= set(";&|()"):
            yield from git_command_in(segment)
            segment = []
        else:
            segment.append(token)
    yield from git_command_in(segment)


def git_command_in(tokens):
    positions = [index for index, token in enumerate(tokens) if token == "git" or token.endswith("/git")]
    if not positions:
        return
    rest = tokens[positions[0] + 1:]
    while rest and rest[0].startswith("-"):
        option = rest.pop(0)
        if option in GLOBAL_OPTIONS_WITH_VALUES and rest:
            rest.pop(0)
    if rest:
        yield GitCommand(subcommand=rest[0], arguments=rest[1:])


def main():
    payload = json.load(sys.stdin)
    for git in git_commands(payload["tool_input"]["command"]):
        for rule in RULES:
            message = rule(git)
            if message:
                print(message, file=sys.stderr)
                return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
