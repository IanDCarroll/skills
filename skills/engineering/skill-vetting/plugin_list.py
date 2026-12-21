"""A library's .claude-plugin/plugin.json: the list of skill folders it publishes, each a skills/ folder of lowercase letters,
digits and hyphens, so a listed path can't reach outside the library."""
import json
import re

PATH = ".claude-plugin/plugin.json"
PUBLISHED_FOLDER = re.compile(r"skills(?:/[a-z0-9-]+)+")


class Unpublishable(ValueError):
    """A plugin.json whose list of published skill folders can't be used."""


def published_folders(plugin):
    folders = [path.removeprefix("./") for path in json.loads(plugin)["skills"]]
    if not folders:
        raise Unpublishable(f"{PATH} publishes no skills")
    for folder in folders:
        if not PUBLISHED_FOLDER.fullmatch(folder):
            raise Unpublishable(f"{PATH} publishes '{folder}', which is not a skills/ folder of lowercase letters, digits and hyphens")
    return folders
