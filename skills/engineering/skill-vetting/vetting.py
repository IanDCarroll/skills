"""Scans the commit provenance approved with SkillSpector, after the provenance checks pass."""
import re
from dataclasses import dataclass

import provenance

FULL_COMMIT = re.compile(r"[0-9a-f]{40}")

LEFT_OUT = ("SKILLSPECTOR_PROVIDER", "LANGCHAIN_TRACING_V2", "LANGSMITH_TRACING")


def scan_command(executable, tree, second_opinion, environment):
    environment = {name: value for name, value in environment.items() if name not in LEFT_OUT}
    if second_opinion:
        return [executable, "scan", "--format", "json", "--", str(tree)], environment | {"SKILLSPECTOR_PROVIDER": "claude_cli"}
    return [executable, "scan", "--format", "json", "--no-llm", "--", str(tree)], environment


def finding_lines(report):
    return [f"{issue['severity']} {issue['location']['file']}:{issue['location']['start_line']} {issue['id']}: {issue['finding']}" for issue in report["issues"]]


@dataclass
class Scan:
    exit_code: int
    report: dict


def vet(host, scanner, repo, commit, workdir, maintainer=None, marketplace_commit=None, declared_fork=False, second_opinion=False):
    """The installed commit is the marketplace's when a marketplace picks it, so that is the one scanned."""
    moving = [name for name in (commit, marketplace_commit) if name and not FULL_COMMIT.fullmatch(name)]
    if moving:
        return [provenance.Result("commit", False, f"'{moving[0]}' is not a full commit: a branch or tag can move")], []
    results = provenance.run_checks(host, repo, commit, workdir, maintainer, marketplace_commit, declared_fork)
    if not results[-1].passed:
        return results, []
    scanned = workdir / "scan"
    scanned.mkdir()
    tree = provenance.tree_at(host, repo, marketplace_commit or commit, scanned)
    scans = [scanner(tree, second_opinion=False)]
    if second_opinion:
        scans.append(scanner(tree, second_opinion=True))
    return results, scans
