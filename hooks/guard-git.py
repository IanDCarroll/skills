"""Blocks git commands that break the git-workflow skill's mechanical rules.

A Claude Code PreToolUse hook on the Bash tool. It reads the hook's JSON
payload on stdin, finds each git command in tool_input.command, and checks it
against every rule in RULES. The first rule that objects blocks the call: its
message goes to stderr and the script exits 2. A line naming git that the
guard can't read, by its quoting or a directory only the shell would expand,
is blocked too. Otherwise it exits 0 silently, leaving the call to the normal
permission flow. It follows the line as the shell runs it: one command per
line, cd and pushd, exported and assigned variables, subshells, pipelines and
background jobs, eval and a shell's -c text, comments, redirections and
here-documents, and git aliases."""
import dataclasses
import json
import os
import re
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
UNREADABLE_MESSAGE = "Blocked: the guard can't read this command line, so it can't check its git commands. Run each git command on its own, with plain quoting and no variables in the paths it names."
GIT_WORD = re.compile(r"\bgit\b")
REBASE_FLAGS_WITH_VALUES = "sXxC"
REBASE_LONG_OPTIONS_WITH_VALUES = {"--onto", "--strategy", "--strategy-option", "--exec"}
REBASE_ACTIONS = {"--continue", "--abort", "--skip", "--quit", "--edit-todo", "--show-current-patch"}
ELSEWHERE_MESSAGE = "Blocked: this command names its repository with --git-dir, --work-tree, GIT_DIR or GIT_WORK_TREE, which the guard can't check. Run it with -C and the repository's folder instead."
REPOSITORY_OPTIONS = ("--git-dir", "--work-tree")
REPOSITORY_VARIABLES = ("GIT_DIR", "GIT_WORK_TREE")
SHELL_PUNCTUATION = "();<>|&\n"
SEPARATOR_CHARACTERS = set(";&|()\n")
OPENING_WORDS = {"{", "}", "!", "if", "then", "elif", "else", "while", "until", "do", "time", "builtin", "command", "exec", "nohup"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
WORD_STARTS = {"", " ", "\t", "\n", ";", "&", "|", "(", ")"}
PROCESS_SUBSTITUTION = re.compile(r"^[<>&|;()\n]*[<>]\($")
CURRENT_BRANCH_NAMES = {"HEAD", "@"}
HERE_DOCUMENT = re.compile(r"<<(?P<strip_tabs>-?)[ \t]*(?P<quote>['\"]?)(?P<delimiter>[\w.-]+)(?P=quote)")


class Unreadable(Exception):
    """A command line whose effect the guard can't tell before it runs."""


@dataclasses.dataclass
class Shell:
    """Where the next command in the line runs, what it inherits, and the aliases already expanded on the way there. A shell
    alias's commands also inherit the -c settings of the git command that ran it."""
    directory: str
    environment: dict
    aliases: frozenset = frozenset()
    configuration: tuple = ()


@dataclasses.dataclass
class GitCommand:
    subcommand: str
    arguments: list
    directory: str
    configuration: list
    environment: dict
    switched_to: str | None = None
    names_repository_elsewhere: bool = False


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
    if git.subcommand == "rebase":
        return [rebased_branch(git) or current_branch]
    refspecs = positional_arguments(git.arguments, PUSH_FLAGS_WITH_VALUES, PUSH_LONG_OPTIONS_WITH_VALUES)[1:] if git.subcommand == "push" else []
    destinations = [literal_branch(refspec.split(":")[-1].removeprefix("refs/heads/")) for refspec in refspecs] or [current_branch]
    return [current_branch if destination in CURRENT_BRANCH_NAMES else destination for destination in destinations]


def rebased_branch(git):
    """The branch a rebase names, which it switches to before rebasing, or None when it rebases the current one."""
    if git.subcommand != "rebase" or REBASE_ACTIONS & set(git.arguments):
        return None
    positional = positional_arguments(git.arguments, REBASE_FLAGS_WITH_VALUES, REBASE_LONG_OPTIONS_WITH_VALUES)
    named = positional[:1] if "--root" in git.arguments else positional[1:2]
    return literal_branch(named[0].removeprefix("refs/heads/")) if named else None


def literal_branch(name):
    """A branch the line names; one the shell would expand first can't be told before it runs."""
    if is_expanded(name):
        raise Unreadable(name)
    return name


def is_expanded(word):
    """Whether the shell expands the word before git sees it."""
    return any(character in word for character in "$`")


def changes_a_branch_elsewhere(git):
    """A branch-changing command whose repository is named some way other than -C or the directory can't be checked."""
    elsewhere = git.names_repository_elsewhere or any(name in git.environment for name in REPOSITORY_VARIABLES)
    if elsewhere and git.subcommand in SUBCOMMANDS_THAT_CHANGE_THE_CURRENT_BRANCH | {"push"}:
        return ELSEWHERE_MESSAGE
    return None


RULES = [skips_hooks, points_hooks_away, turns_hooks_off_by_environment, force_pushes, opts_in_to_trunk_based_work, changes_a_branch_elsewhere, changes_main]


def git_commands(command_line, directory, read=read_git):
    """Each git command in order, each knowing the branch an earlier command in the line switched its repository to."""
    switched = {}
    for git in git_commands_as_written(command_line, Shell(directory, {}), read):
        where = repository(git.directory, read)
        git.switched_to = switched.get(where)
        target = branch_switched_to(git)
        if target and is_expanded(target):
            target = UNKNOWN_BRANCH
        if target:
            switched[where] = target
        yield git


def repository(directory, read):
    """The work tree a directory is in, so every path to one repository names it alike."""
    return read(directory, "rev-parse", "--show-toplevel") or os.path.realpath(directory)


def branch_switched_to(git):
    """The branch a checkout, switch or rebase leaves the directory on, UNKNOWN_BRANCH when only running it would tell, or None
    when it switches no branch."""
    if git.subcommand == "rebase":
        return rebased_branch(git)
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


def git_commands_as_written(command_line, shell, read):
    """Each git command as the line runs it. A subshell's, a pipeline stage's and a background job's changes of directory and
    environment end with them; any other command's carry on to the next. bash runs a pipeline's last stage in a subshell and
    zsh in the current shell, so a change there can't be told."""
    shells = [shell]
    previous = ""
    for segment, separator in segments(command_line):
        stage = copied(shells[-1])
        yield from segment_commands(segment, stage, read)
        changed = (stage.directory, stage.environment) != (shells[-1].directory, shells[-1].environment)
        if changed and is_a_pipe(previous) and not runs_in_a_subshell(separator):
            raise Unreadable(segment)
        if not (runs_in_a_subshell(previous) or runs_in_a_subshell(separator)):
            shells[-1].directory, shells[-1].environment = stage.directory, stage.environment
        shells = shells_after(shells, separator)
        previous = separator


def segments(command_line):
    """Each simple command's words with the separator after it, its redirections left out. A process substitution's commands
    can't be told apart from the words around them."""
    lexer = shlex.shlex(without_comments_and_documents(command_line), posix=True, punctuation_chars=SHELL_PUNCTUATION)
    lexer.whitespace_split = True
    lexer.whitespace = " \t\r"
    lexer.commenters = ""
    tokens = iter(lexer)
    segment = []
    for token in tokens:
        if PROCESS_SUBSTITUTION.search(token):
            raise Unreadable(token)
        if is_redirection(token):
            if segment and segment[-1].isdigit():
                segment.pop()
            next(tokens, "")
        elif set(token) <= SEPARATOR_CHARACTERS:
            yield segment, token
            segment = []
        else:
            segment.append(token)
    yield segment, ""


def without_comments_and_documents(text):
    """The command line with its line continuations, comments and here-document bodies cut out, as the shell reads them, so none
    is read as commands. A command substitution inside double quotes starts its quoting afresh, as in the shell. A here-document
    the guard can't find the end of, or ANSI-C quoting, can't be read."""
    kept, documents, quote, index = [], [], "", 0
    substitutions = []
    while index < len(text):
        character = text[index]
        step = 1
        if quote == "'":
            quote = "" if character == "'" else quote
        elif text.startswith("\\\n", index):
            index += 2
            continue
        elif character == "\\":
            step = 2
        elif quote == '"' and text.startswith("$(", index):
            substitutions.append(0)
            quote = ""
            step = 2
        elif quote == '"':
            quote = "" if character == '"' else quote
        elif substitutions and character == "(":
            substitutions[-1] += 1
        elif substitutions and character == ")":
            if substitutions[-1]:
                substitutions[-1] -= 1
            else:
                substitutions.pop()
                quote = '"'
        elif character in "'\"":
            quote = character
        elif text.startswith("$'", index):
            raise Unreadable(text[index:])
        elif character == "#" and (kept[-1] if kept else "") in WORD_STARTS:
            end_of_line = text.find("\n", index)
            index = len(text) if end_of_line == -1 else end_of_line
            continue
        elif text.startswith("<<<", index):
            step = 3
        elif text.startswith("<<", index):
            document = HERE_DOCUMENT.match(text, index)
            if not document:
                raise Unreadable(text[index:])
            documents.append(document)
            step = len(document[0])
        elif character == "\n" and documents:
            kept.append(character)
            index = after_documents(text, index + 1, documents)
            documents = []
            continue
        kept.append(text[index:index + step])
        index += step
    if documents:
        raise Unreadable(documents)
    return "".join(kept)


def after_documents(text, start, documents):
    """Where the command line goes on after the bodies of the here-documents opened on one line, each ending at a line that is its
    delimiter alone, after leading tabs for <<-."""
    lines = text[start:].split("\n")
    number = 0
    for document in documents:
        while number < len(lines) and (lines[number].lstrip("\t") if document["strip_tabs"] else lines[number]) != document["delimiter"]:
            number += 1
        if number == len(lines):
            raise Unreadable(document["delimiter"])
        number += 1
    return min(len(text), start + sum(len(line) + 1 for line in lines[:number]))


def is_redirection(token):
    return set(token) <= set(SHELL_PUNCTUATION) and ("<" in token or ">" in token)


def runs_in_a_subshell(separator):
    return separator.strip("()\n;") in ("|", "|&", "&")


def is_a_pipe(separator):
    return separator.strip("()\n;") in ("|", "|&")


def copied(shell):
    return dataclasses.replace(shell, environment=dict(shell.environment))


def shells_after(shells, token):
    for character in token:
        if character == "(":
            shells = shells + [copied(shells[-1])]
        elif character == ")" and len(shells) > 1:
            shells = shells[:-1]
    return shells


def segment_commands(tokens, shell, read):
    """A cd or an assignment changes the shell the later commands run in, eval and a shell's -c run their text as a command line,
    and any other segment may hold a git command. git inside a substitution the line quotes can't be told apart."""
    while tokens[:1] and tokens[0] in OPENING_WORDS:
        tokens = tokens[1:]
    if any(("$(" in token or "`" in token) and GIT_WORD.search(token) for token in tokens):
        raise Unreadable(tokens)
    if tokens[:1] in (["cd"], ["pushd"]):
        shell.directory = changed_directory(shell.directory, tokens[0], [token for token in tokens[1:] if token == "-" or not token.startswith("-")])
    elif tokens[:1] == ["popd"]:
        raise Unreadable(tokens)
    elif tokens[:1] == ["eval"]:
        yield from git_commands_as_written(" ".join(tokens[1:]), shell, read)
    elif tokens[:1] and os.path.basename(tokens[0]) in SHELLS and shell_command_text(tokens) is not None:
        yield from git_commands_as_written(shell_command_text(tokens), copied(shell), read)
    elif tokens[:1] == ["export"] or (tokens and all(is_assignment(token) for token in tokens)):
        shell.environment |= assignments(tokens)
    else:
        yield from git_command_in(tokens, shell, read)


def shell_command_text(tokens):
    """The text a shell runs with -c, or None when it runs no -c text."""
    for index, token in enumerate(tokens[1:-1], 1):
        if token.startswith("-") and not token.startswith("--") and "c" in token:
            return tokens[index + 1]
    return None


def changed_directory(directory, command, operands):
    """The directory a cd or pushd leaves; the previous one, or a pushd that swaps the stack, can't be told before it runs."""
    target = operands[0] if operands else ("~" if command == "cd" else "-")
    if target == "-" or target.startswith("+"):
        raise Unreadable(target)
    return resolved_directory(directory, target)


def resolved_directory(directory, path):
    """A path the line names; one the shell would expand first can't be told before it runs."""
    if is_expanded(path):
        raise Unreadable(path)
    return os.path.join(directory, os.path.expanduser(path))


def assignments(tokens):
    return dict(token.split("=", 1) for token in tokens if is_assignment(token))


def git_command_in(tokens, shell, read):
    positions = [index for index, token in enumerate(tokens) if token == "git" or token.endswith("/git")]
    if not positions:
        return
    environment = shell.environment | assignments(tokens[:positions[0]])
    directory = shell.directory
    rest = tokens[positions[0] + 1:]
    configuration = list(shell.configuration)
    elsewhere = False
    while rest and rest[0].startswith("-"):
        option = rest.pop(0)
        elsewhere = elsewhere or option.partition("=")[0] in REPOSITORY_OPTIONS
        if option in GLOBAL_OPTIONS_WITH_VALUES and rest:
            value = rest.pop(0)
            if option == "-C":
                directory = resolved_directory(directory, value)
            if option == "-c":
                key, _, setting = value.partition("=")
                configuration.append((key, setting))
            if option == "--config-env":
                configuration.append((value.partition("=")[0], None))
        elif option.startswith("--config-env="):
            configuration.append((option.removeprefix("--config-env=").partition("=")[0], None))
    if rest:
        git = GitCommand(subcommand=rest[0], arguments=rest[1:], directory=directory, configuration=configuration, environment=environment, names_repository_elsewhere=elsewhere)
        yield from expanded(git, shell.aliases, read)


def expanded(git, aliases, read):
    """The command an alias stands for, as git runs it. git ignores an alias named for one of its commands, and runs a shell
    alias as a command line with the alias's arguments after it."""
    name = git.subcommand.lower()
    body = None if name in aliases else alias_for(git, read)
    if body is None:
        yield git
    elif body.startswith("!"):
        line = " ".join([body[1:], shlex.join(git.arguments)])
        yield from git_commands_as_written(line, Shell(git.directory, git.environment, aliases | {name}, tuple(git.configuration)), read)
    else:
        words = shlex.split(body)
        yield from expanded(dataclasses.replace(git, subcommand=words[0], arguments=words[1:] + git.arguments), aliases | {name}, read)


def alias_for(git, read):
    if git.subcommand in read(git.directory, "--list-cmds=main,others").split():
        return None
    key = f"alias.{git.subcommand.lower()}"
    inline = [value for setting, value in git.configuration if setting.lower() == key and value is not None]
    return inline[-1] if inline else read(git.directory, "config", "--get", key) or None


def is_assignment(token):
    name, equals, _ = token.partition("=")
    return bool(equals) and name.isidentifier()


def main():
    payload = json.load(sys.stdin)
    command_line = payload["tool_input"]["command"]
    try:
        commands = list(git_commands(command_line, payload["cwd"]))
        message = next((message for git in commands for rule in RULES if (message := rule(git))), None)
    except (ValueError, Unreadable):
        if GIT_WORD.search(command_line):
            print(UNREADABLE_MESSAGE, file=sys.stderr)
            return 2
        return 0
    if message:
        print(message, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
