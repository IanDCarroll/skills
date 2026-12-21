"""Reads a hooks document SkillSpector calls opaque. SkillSpector calls every command hook opaque unless it proves the hook uploads
data, so it never follows a hook into the script it runs. A document passes only when it is strict JSON with hooks as its only key,
and every handler is exactly a command running one script in the tree, by python3 or bash, that SkillSpector scanned."""
import re

import reviewed

SCRIPT_COMMAND = re.compile(r'(?P<interpreter>python3|bash) "(?:\$CLAUDE_PROJECT_DIR|\$\{CLAUDE_PLUGIN_ROOT\})/(?P<path>[\w.-]+(?:/[\w.-]+)*)"')
EVENT = re.compile(r"[A-Za-z]+")
MATCHER = re.compile(r"[\w|.*()-]*")


def script_command(command):
    """The interpreter and the path of the one script a hook command runs, or None for any other command."""
    found = SCRIPT_COMMAND.fullmatch(command)
    if not found or ".." in found["path"].split("/"):
        return None
    return found["interpreter"], found["path"]


def handler_problem(handler, tree, scanned):
    if not isinstance(handler, dict) or set(handler) != {"type", "command"} or handler["type"] != "command":
        return f"a handler is not exactly a command: {handler!r}"
    script = script_command(handler["command"]) if isinstance(handler["command"], str) else None
    if not script:
        return f"a command runs more than one script by python3 or bash: {handler['command']!r}"
    path = tree / script[1]
    if path.is_symlink() or not path.is_file() or script[1] not in scanned:
        return f"{script[1]} is not a regular file SkillSpector scanned"
    return ""


def handlers(document):
    """Every handler under every event and matcher group, or None when the document's shape is anything else."""
    if not isinstance(document, dict) or set(document) != {"hooks"} or not isinstance(document["hooks"], dict):
        return None
    found = []
    for event, groups in document["hooks"].items():
        if not EVENT.fullmatch(event) or not isinstance(groups, list):
            return None
        for group in groups:
            if not isinstance(group, dict) or not set(group) <= {"matcher", "hooks"} or not isinstance(group.get("hooks"), list):
                return None
            if not isinstance(group.get("matcher", ""), str) or not MATCHER.fullmatch(group.get("matcher", "")):
                return None
            found += group["hooks"]
    return found


def held(text, tree, scanned):
    """Why the document holds, or nothing when it passes."""
    try:
        document = reviewed.parsed(text)
    except ValueError as error:
        return f"not strict JSON: {error}"
    listed = handlers(document)
    if listed is None:
        return f"not a document of hooks alone: {sorted(document) if isinstance(document, dict) else document!r}"
    return next((problem for problem in (handler_problem(handler, tree, scanned) for handler in listed) if problem), "")
