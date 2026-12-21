"""Checks that a skills library comes from its maintainer, before it is vetted.

check REPO COMMIT [--maintainer OWNER] [--marketplace-commit COMMIT] [--declared-fork] runs steps 2 to 5.
compare REPO COMMIT INSTALLED runs step 6, after an install.
releases REPO COMMIT reports each release tag newer than a locked commit's tag."""
import argparse
import json
import pathlib
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, replace


@dataclass
class Result:
    check: str
    passed: bool
    message: str


def check_repo(answer, repo, maintainer, declared_fork=False):
    if answer["full_name"] != repo:
        return Result("repo", False, f"the code host answers '{answer['full_name']}' for '{repo}', a renamed or moved repo")
    if answer["fork"] and not declared_fork:
        return Result("repo", False, f"'{repo}' is a fork of '{answer['parent']['full_name']}'")
    owner = answer["owner"]["login"]
    if owner != maintainer:
        return Result("repo", False, f"owner '{owner}' is not the maintainer '{maintainer}'")
    if answer["fork"]:
        return Result("repo", True, f"'{repo}' is a declared fork of '{answer['parent']['full_name']}', owned by the maintainer '{maintainer}'")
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


def newer_release_tags(commit, listing):
    """Each release tag with a higher version number than the locked commit's own tag, oldest first,
    or None when the locked commit is on no tag."""
    tags = release_tags(listing)
    names = list(tags)
    commits = list(tags.values())
    if commit not in commits:
        return None
    return names[commits.index(commit) + 1:]


def release_tags(listing):
    """Each release tag's commit, oldest version first: a release tag ends in a version number, so a pre-release is none.
    An annotated tag's commit is on its peeled line, the one ending ^{}."""
    tags = {}
    for line in listing.splitlines():
        sha, name = line.split("\trefs/tags/")
        tags[name.removesuffix("^{}")] = sha
    return {name: tags[name] for name in sorted((name for name in tags if version(name)), key=version)}


VERSION = re.compile(r"(?:^|[@/]|[-_](?=[vV]?\d+\.\d))[vV]?(?P<number>\d+(?:\.\d+)*)$")
"""The number a tag ends with: alone, after @ or /, or dotted after a hyphen or underscore, each with an optional v. So
v1.0.0-rc.5, 3.0.0rc1, v3.0.0-rc-1 and nightly-20241201 end in none."""
EARLIER_VERSION = re.compile(r"\d\.\d")
"""A dotted number before the one a tag ends with, as in v3.0.0-beta-3.1, makes the tag a pre-release."""


def version(tag):
    """The release version a tag names, so v1.2.0 and a package's skills@1.2.0 both name version 1.2.0, or None when it names none."""
    match = VERSION.search(tag)
    if match is None or EARLIER_VERSION.search(tag[:match.start()]):
        return None
    return tuple(int(part) for part in match["number"].split("."))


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


def run_checks(host, repo, commit, workdir, maintainer=None, marketplace_commit=None, declared_fork=False):
    answer = host.repo(repo)
    results = [check_repo(answer, repo, maintainer or repo.split("/")[0], declared_fork)]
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


def tree_at(host, repo, commit, workdir):
    clone = fresh_clone(host.clone_url(repo), workdir / "clone")
    tree = workdir / "tree"
    tree.mkdir()
    git(clone, f"--work-tree={tree}", "checkout", commit, "--", ".")
    return tree


def compare_installed(host, repo, commit, installed, workdir):
    tree = tree_at(host, repo, commit, workdir)
    found = differences(tree, pathlib.Path(installed))
    if found:
        return Result("installed copy", False, f"differs from {repo} at {commit}: " + "; ".join(found))
    return Result("installed copy", True, f"matches {repo} at {commit}")


class CodeHostCli:
    """The code host, reached through its CLI, gh."""

    def api(self, path):
        return json.loads(subprocess.run(["gh", "api", path], check=True, capture_output=True, text=True).stdout)

    def repo(self, name):
        return self.api(f"repos/{name}")

    def commit(self, name, sha):
        return self.api(f"repos/{name}/commits/{sha}")

    def clone_url(self, name):
        return f"https://github.com/{name}.git"

    def tags(self, name):
        return subprocess.run(["git", "ls-remote", "--tags", self.clone_url(name)], check=True, capture_output=True, text=True).stdout


def report(result):
    print(f"{'PASS' if result.passed else 'FAIL'} {result.check}: {result.message}")


def parse(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="steps 2 to 5: repo, ancestry, signature, a marketplace's commit")
    check.add_argument("repo", help="owner/name")
    check.add_argument("commit")
    check.add_argument("--maintainer", help="the owner found in step 1; defaults to the repo's owner")
    check.add_argument("--marketplace-commit", help="the commit a marketplace picked")
    check.add_argument("--declared-fork", action="store_true", help="the user chose this fork as the library, so its fork flag passes")
    compare = commands.add_parser("compare", help="step 6: the upstream tree at the commit against an installed copy")
    compare.add_argument("repo", help="owner/name")
    compare.add_argument("commit")
    compare.add_argument("installed", help="the installed copy's folder")
    releases = commands.add_parser("releases", help="the release tags newer than a locked commit's tag")
    releases.add_argument("repo", help="owner/name")
    releases.add_argument("commit", help="the locked commit")
    return parser.parse_args(argv)


def main(argv, host):
    arguments = parse(argv)
    if arguments.command == "releases":
        listing = host.tags(arguments.repo)
        newer = newer_release_tags(arguments.commit, listing)
        if newer is None:
            tags = list(release_tags(listing))
            newest = f"the newest tag is {tags[-1]}" if tags else "the repo has no release tags"
            print(f"ON NO TAG {arguments.repo} {arguments.commit}: {newest}")
            return 0
        for tag in newer:
            print(f"NEWER RELEASE {arguments.repo} {arguments.commit}: {tag}")
        if not newer:
            print(f"NO NEWER RELEASE {arguments.repo} {arguments.commit}")
        return 0
    with tempfile.TemporaryDirectory() as workdir:
        if arguments.command == "compare":
            result = compare_installed(host, arguments.repo, arguments.commit, arguments.installed, pathlib.Path(workdir))
            report(result)
            return 0 if result.passed else 1
        results = run_checks(host, arguments.repo, arguments.commit, pathlib.Path(workdir), arguments.maintainer, arguments.marketplace_commit, arguments.declared_fork)
    for result in results:
        report(result)
    if not results[-1].passed:
        print("STOPPED: provenance failed, do not vet this library")
        return 1
    print(f"APPROVED {arguments.repo} {arguments.commit}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], CodeHostCli()))
