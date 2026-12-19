"""Checks that a skills library comes from its maintainer, before it is vetted."""
import pathlib
import subprocess
from dataclasses import dataclass, replace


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


def git(directory, *arguments):
    return subprocess.run(["git", "-C", str(directory), *arguments], check=True, capture_output=True, text=True).stdout


def fresh_clone(url, directory):
    subprocess.run(["git", "clone", "--quiet", url, str(directory)], check=True, capture_output=True, text=True)
    return directory


def check_ancestry(clone, commit, default_branch):
    found = subprocess.run(["git", "-C", str(clone), "cat-file", "-e", f"{commit}^{{commit}}"], capture_output=True)
    if found.returncode != 0:
        return Result("ancestry", False, f"{commit} is not in a fresh clone: an imposter, on no branch or tag")
    tags = git(clone, "tag", "--contains", commit).split()
    if tags:
        return Result("ancestry", True, f"{commit} is on release tag {tags[0]}")
    branches = [line.strip() for line in git(clone, "branch", "-r", "--contains", commit).splitlines()]
    if f"origin/{default_branch}" in branches:
        return Result("ancestry", True, f"{commit} is on the default branch {default_branch}")
    if branches:
        return Result("ancestry", False, f"{commit} is on {', '.join(branches)} but on no release tag or the default branch {default_branch}")
    return Result("ancestry", False, f"{commit} is on no branch or tag: an imposter")


def record_signature(answer):
    verification = answer["commit"]["verification"]
    if not verification["verified"]:
        return Result("signature", True, f"recorded, not required: not verified ({verification['reason']})")
    signer = (answer.get("committer") or {}).get("login")
    if signer == "web-flow":
        return Result("signature", True, "recorded: verified with the code host's web-flow key, made in its web editor")
    return Result("signature", True, f"recorded: verified with the key of committer '{signer}'")


def check_commit(host, repo, clone, commit, default_branch):
    ancestry = check_ancestry(clone, commit, default_branch)
    if not ancestry.passed:
        return [ancestry]
    return [ancestry, record_signature(host.commit(repo, commit))]


def run_checks(host, repo, commit, workdir, maintainer=None, marketplace_commit=None):
    answer = host.repo(repo)
    results = [check_repo(answer, repo, maintainer or repo.split("/")[0])]
    if not results[-1].passed:
        return results
    clone = fresh_clone(host.clone_url(repo), workdir / "clone")
    results += check_commit(host, repo, clone, commit, answer["default_branch"])
    if not results[-1].passed or not marketplace_commit:
        return results
    marketplace = check_commit(host, repo, clone, marketplace_commit, answer["default_branch"])
    return results + [replace(result, check=f"marketplace {result.check}") for result in marketplace]


def files_under(directory):
    return {path.relative_to(directory).as_posix() for path in directory.rglob("*") if path.is_file() and ".git" not in path.relative_to(directory).parts}


def differences(upstream, installed):
    upstream_files, installed_files = files_under(upstream), files_under(installed)
    found = [f"only upstream: {name}" for name in sorted(upstream_files - installed_files)]
    found += [f"only installed: {name}" for name in sorted(installed_files - upstream_files)]
    found += [f"differs: {name}" for name in sorted(upstream_files & installed_files) if (upstream / name).read_bytes() != (installed / name).read_bytes()]
    return found


def compare_installed(host, repo, commit, installed, workdir):
    clone = fresh_clone(host.clone_url(repo), workdir / "clone")
    tree = workdir / "tree"
    tree.mkdir()
    git(clone, f"--work-tree={tree}", "checkout", commit, "--", ".")
    found = differences(tree, pathlib.Path(installed))
    if found:
        return Result("installed copy", False, f"differs from {repo} at {commit}: " + "; ".join(found))
    return Result("installed copy", True, f"matches {repo} at {commit}")
