"""Checks that a skills library comes from its maintainer, before it is vetted."""
from dataclasses import dataclass


@dataclass
class Result:
    check: str
    passed: bool
    message: str


def check_repo(answer, repo, maintainer):
    if answer["full_name"] != repo:
        return Result("repo", False, f"the code host answers '{answer['full_name']}' for '{repo}', a renamed or moved repo")
    if answer["fork"]:
        return Result("repo", False, f"'{repo}' is a fork")
    owner = answer["owner"]["login"]
    if owner != maintainer:
        return Result("repo", False, f"owner '{owner}' is not the maintainer '{maintainer}'")
    return Result("repo", True, f"'{repo}' is not a fork and is owned by the maintainer '{maintainer}'")
