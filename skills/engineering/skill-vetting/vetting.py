"""Scans the commit provenance approved with SkillSpector, after the provenance checks pass.

vetting.py REPO COMMIT [--folder FOLDER] [--maintainer OWNER] [--marketplace-commit COMMIT] [--declared-fork] [--second-opinion]"""
import argparse
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass

import provenance

USER_LEVEL_INSTALL = pathlib.Path.home() / ".local" / "bin" / "skillspector"
REFERENCE_BASELINE = pathlib.Path(__file__).resolve().parent / "reference-baseline.json"
FULL_COMMIT = re.compile(r"[0-9a-f]{40}")

LEFT_OUT = ("SKILLSPECTOR_PROVIDER", "LANGCHAIN_TRACING_V2", "LANGSMITH_TRACING")
DEPENDENCY_RULES = frozenset({"SC1", "SC4", "SC5", "SC6", "SC10"})


def scan_command(executable, tree, second_opinion, environment):
    environment = {name: value for name, value in environment.items() if name not in LEFT_OUT}
    if second_opinion:
        return [executable, "scan", "--format", "json", "--", str(tree)], environment | {"SKILLSPECTOR_PROVIDER": "claude_cli"}
    return [executable, "scan", "--format", "json", "--no-llm", "--", str(tree)], environment


def split_findings(report):
    """Unpinned, vulnerable, abandoned, look-alike and redirected packages belong to the separate package check."""
    dependency = [issue for issue in report["issues"] if issue["id"] in DEPENDENCY_RULES]
    skill = [issue for issue in report["issues"] if issue["id"] not in DEPENDENCY_RULES]
    return dependency, skill


def beyond_baseline(findings, baseline, repo, folder=None):
    """Matched by rule and surface, never by file and line, so another library's findings can be compared.
    A false positive the user recorded is matched by library, rule, file and evidence, so it survives a moved line;
    the library is its repo and the folder it lives in, so a record cannot match the same path in another folder."""
    known = {(match["rule"], match["surface"]) for match in baseline["findings"]}
    dismissed = {(match["rule"], match["file"], match["finding"]) for match in baseline.get("false_positives", []) if (match["repo"], match["folder"]) == (repo, folder)}
    return [issue for issue in findings if (issue["id"], issue["surface"]) not in known and (issue["id"], issue["location"]["file"], issue["finding"]) not in dismissed]


def skipped_files(report):
    """SkillSpector's own record of each file it could not fully inspect or left out of its scope, with its reason."""
    completeness = report["analysis_completeness"]
    return completeness["ledger_exceptions"] + completeness["scope_exclusions"]


def skip_lines(skips):
    return [f"{skip['path']}: {skip['reason_code']}, {skip['message']}" for skip in skips]


def finding_lines(findings):
    return [f"{issue['severity']} {issue['location']['file']}:{issue['location']['start_line']} {issue['id']}: {issue['finding']}" for issue in findings]


@dataclass
class Scan:
    exit_code: int
    report: dict


def vet(host, scanner, repo, commit, workdir, maintainer=None, marketplace_commit=None, declared_fork=False, second_opinion=False, folder=None):
    """The installed commit is the marketplace's when a marketplace picks it, so that is the one scanned."""
    moving = [name for name in (commit, marketplace_commit) if name and not FULL_COMMIT.fullmatch(name)]
    if moving:
        return [provenance.Result("commit", False, f"'{moving[0]}' is not a full commit: a branch or tag can move")], []
    results = provenance.run_checks(host, repo, commit, workdir, maintainer, marketplace_commit, declared_fork)
    if not results[-1].passed:
        return results, []
    scanned = workdir / "scan"
    scanned.mkdir()
    tree = provenance.tree_at(host, repo, marketplace_commit or commit, scanned) / (folder or "")
    scans = [scanner(tree, second_opinion=False)]
    if second_opinion:
        scans.append(scanner(tree, second_opinion=True))
    return results, scans


class SkillSpectorCli:
    """SkillSpector, run on a local tree; exit 2 means it could not finish the scan."""

    def __init__(self, executable):
        self.executable = executable

    def __call__(self, tree, second_opinion):
        arguments, environment = scan_command(self.executable, tree, second_opinion, os.environ)
        finished = subprocess.run(arguments, env=environment, capture_output=True, text=True)
        if finished.returncode == 2:
            print(finished.stderr, file=sys.stderr)
            return Scan(2, {})
        return Scan(finished.returncode, json.loads(finished.stdout))


def held_reasons(scan, baseline, repo, folder):
    """SkillSpector's recommendation counts dependency findings, so the verdict rests on the skill findings alone.
    Partial coverage passes when every skipped file is of a kind the reference scans also skip; a partial scan that names no skipped file holds."""
    reasons = []
    beyond = beyond_baseline(split_findings(scan.report)[1], baseline, repo, folder)
    if beyond:
        reasons.append(f"{len(beyond)} skill findings beyond the baseline")
    completeness = scan.report["analysis_completeness"]
    skips = skipped_files(scan.report)
    unknown = sorted({skip["reason_code"] for skip in skips} - set(baseline["skip_kinds"]))
    if unknown:
        reasons.append(f"skipped files of a kind the references do not skip: {', '.join(unknown)}")
    elif not completeness["is_complete"] and not skips:
        reasons.append(f"{completeness['status']} coverage with no skipped file named")
    return reasons


def report_scan(name, scan):
    dependency, skill = split_findings(scan.report)
    print(f"{name}:")
    for line in finding_lines(skill):
        print(f"  {line}")
    risk, completeness = scan.report["risk_assessment"], scan.report["analysis_completeness"]
    print(f"  {len(skill)} skill findings; {risk['recommendation']}, score {risk['score']}, highest {risk['max_issue_severity']}; {completeness['status']} coverage; model stage {'on' if scan.report['metadata']['llm_requested'] else 'off'}")
    skips = skipped_files(scan.report)
    if skips:
        print(f"{name}, {len(skips)} skipped files:")
        for line in skip_lines(skips):
            print(f"  {line}")
    if dependency:
        print(f"{name}, dependency findings for the separate package check:")
        for line in finding_lines(dependency):
            print(f"  {line}")


def parse(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repo", help="owner/name")
    parser.add_argument("commit", help="the full commit to install")
    parser.add_argument("--folder", help="the folder the library lives in, when it shares its repo")
    parser.add_argument("--maintainer", help="the owner found in step 1; defaults to the repo's owner")
    parser.add_argument("--marketplace-commit", help="the full commit a marketplace picked; it is the one scanned")
    parser.add_argument("--declared-fork", action="store_true", help="the user chose this fork as the library")
    parser.add_argument("--second-opinion", action="store_true", help="also scan with the model stage through the local claude login")
    return parser.parse_args(argv)


def main(argv, host, scanner, baseline):
    arguments = parse(argv)
    with tempfile.TemporaryDirectory() as workdir:
        results, scans = vet(host, scanner, arguments.repo, arguments.commit, pathlib.Path(workdir), arguments.maintainer, arguments.marketplace_commit, arguments.declared_fork, arguments.second_opinion, arguments.folder)
    for result in results:
        provenance.report(result)
    if not scans:
        print("STOPPED: provenance failed, nothing scanned")
        return 1
    if any(scan.exit_code == 2 for scan in scans):
        print("STOPPED: SkillSpector could not finish the scan")
        return 1
    scanned = arguments.marketplace_commit or arguments.commit
    reasons = []
    for name, scan in zip(("static scan", "second opinion (claude_cli)"), scans):
        report_scan(name, scan)
        reasons += held_reasons(scan, baseline, arguments.repo, arguments.folder)
    if not baseline["reviewed"]:
        reasons.append("the reference baseline is unreviewed")
    if reasons:
        print(f"HELD {arguments.repo} {scanned}: {'; '.join(reasons)}")
        return 1
    print(f"VETTED {arguments.repo} {scanned}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], provenance.CodeHostCli(), SkillSpectorCli(shutil.which("skillspector") or str(USER_LEVEL_INSTALL)), json.loads(REFERENCE_BASELINE.read_text())))
