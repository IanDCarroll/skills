"""Scans the commit provenance approved with SkillSpector, after the provenance checks pass.

vetting.py REPO COMMIT [--folder FOLDER] [--maintainer OWNER] [--marketplace-commit COMMIT] [--declared-fork] [--second-opinion] [--records FILE]"""
import argparse
import collections
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field, replace

import provenance

HERE = pathlib.Path(__file__).resolve().parent
SCANNER = HERE / ".venv" / "bin" / "skillspector"
RECORDS = HERE / "triage-records.json"
FULL_COMMIT = re.compile(r"[0-9a-f]{40}")

LEFT_OUT = ("SKILLSPECTOR_PROVIDER", "LANGCHAIN_TRACING_V2", "LANGSMITH_TRACING")
DEPENDENCY_RULES = frozenset({"SC1", "SC4", "SC5", "SC6", "SC10"})
PLUGIN_LIST = ".claude-plugin/plugin.json"
NAMED_SKILL = re.compile(r"skills?/(?P<name>[^/\s]+)/SKILL\.md", re.IGNORECASE)


def scan_command(tree, second_opinion, environment):
    environment = {name: value for name, value in environment.items() if name not in LEFT_OUT}
    if second_opinion:
        return [str(SCANNER), "scan", "--format", "json", "--", str(tree)], environment | {"SKILLSPECTOR_PROVIDER": "claude_cli"}
    return [str(SCANNER), "scan", "--format", "json", "--no-llm", "--", str(tree)], environment


def split_findings(report):
    """Unpinned, vulnerable, abandoned, look-alike and redirected packages belong to the separate package check."""
    dependency = [issue for issue in report["issues"] if issue["id"] in DEPENDENCY_RULES]
    skill = [issue for issue in report["issues"] if issue["id"] not in DEPENDENCY_RULES]
    return dependency, skill


def names_a_skill_in_library(issue, records, library_skills):
    """A reviewed condition passes its rule's finding when the skill path it flags names a skill inside the scanned library."""
    ruled = {entry["rule"] for entry in records["conditions"] if entry["condition"] == "named_skill_in_library"}
    named = NAMED_SKILL.search(issue["finding"])
    return issue["id"] in ruled and named is not None and named["name"] in library_skills


def unrecorded_findings(findings, records, repo, folder=None, library_skills=frozenset()):
    """A recorded finding is matched by library, rule, file and the whole text of the flagged line, so it survives a moved line
    and a new line carrying the same command holds; the library is its repo and the folder it lives in, so a record cannot match
    the same path in another folder. A reviewed category passes its rule in every library."""
    recorded = {(match["rule"], match["file"], match["line"]) for match in records["reviewed_findings"] if (match["repo"], match["folder"]) == (repo, folder)}
    allowed = {entry["rule"] for entry in records["categories"]}
    return [issue for issue in findings if issue["id"] not in allowed and (issue["id"], issue["location"]["file"], issue["flagged_line"]) not in recorded and not names_a_skill_in_library(issue, records, library_skills)]


def skipped_files(report):
    """SkillSpector's own record of each file it could not fully inspect or left out of its scope, with its reason."""
    completeness = report["analysis_completeness"]
    return completeness["ledger_exceptions"] + completeness["scope_exclusions"]


def unrecorded_skips(skips, records, repo, folder=None):
    """A recorded skip is matched by library, file, SkillSpector's reason and, when the parser reported one, the text of its span,
    so new text in a skipped file holds; no category passes a whole kind of skip."""
    recorded = {(match["file"], match["reason_code"], match.get("span")) for match in records["reviewed_skips"] if (match["repo"], match["folder"]) == (repo, folder)}
    return [skip for skip in skips if (skip["path"], skip["reason_code"], skip.get("span")) not in recorded]


def span_offsets(skip):
    diagnostic = skip.get("parser_diagnostic")
    return f" (characters {diagnostic['source_start_offset']} to {diagnostic['source_end_offset']})" if diagnostic else ""


def skip_lines(skips):
    return [f"{skip['path']}: {skip['reason_code']}, {skip['message']}{span_offsets(skip)}" for skip in skips]


def finding_lines(findings):
    return [f"{issue['severity']} {issue['location']['file']}:{issue['location']['start_line']} {issue['id']}: {issue['finding']}" for issue in findings]


def file_text(tree, path):
    """Unconverted line endings, so SkillSpector's character offsets land where it reported them."""
    with (tree / path).open(encoding="utf-8", newline="") as file:
        return file.read()


def flagged_line(tree, path, number):
    return file_text(tree, path).splitlines()[number - 1].strip()


def span_text(tree, path, start, end):
    return file_text(tree, path)[start:end]


def with_span(tree, skip):
    diagnostic = skip.get("parser_diagnostic")
    if diagnostic is None:
        return skip
    return skip | {"span": span_text(tree, skip["path"], diagnostic["source_start_offset"], diagnostic["source_end_offset"])}


def read_flagged_text(tree, report):
    """Each finding's whole flagged line and each skip's reported span, read from the scanned tree before it is gone."""
    issues = [issue | {"flagged_line": flagged_line(tree, issue["location"]["file"], issue["location"]["start_line"])} for issue in report["issues"]]
    completeness = report["analysis_completeness"]
    spanned = {kind: [with_span(tree, skip) for skip in completeness[kind]] for kind in ("ledger_exceptions", "scope_exclusions")}
    return report | {"issues": issues, "analysis_completeness": completeness | spanned}


@dataclass
class Scan:
    exit_code: int
    report: dict
    library_skills: frozenset = field(default_factory=frozenset)


def library_skills(tree):
    """The name of each folder holding a SKILL.md, anywhere in the scanned tree."""
    return frozenset(path.parent.name for path in tree.rglob("SKILL.md"))


def library_tree(checkout, folder, workdir):
    """A library built from plugin.json is the skill folders it publishes, copied at their paths in the repo; any other library is its folder."""
    if folder != PLUGIN_LIST:
        return checkout / (folder or "")
    published = workdir / "published"
    for path in json.loads((checkout / folder).read_text())["skills"]:
        shutil.copytree(checkout / path, published / path, symlinks=True)
    return published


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
    tree = library_tree(provenance.tree_at(host, repo, marketplace_commit or commit, scanned), folder, workdir)
    scans = [scanner(tree, second_opinion=False)]
    if second_opinion:
        scans.append(scanner(tree, second_opinion=True))
    return results, [replace(scan, report=read_flagged_text(tree, scan.report), library_skills=library_skills(tree)) if scan.exit_code != 2 else scan for scan in scans]


class SkillSpectorCli:
    """SkillSpector, run on a local tree; exit 2 means it could not finish the scan."""

    def __call__(self, tree, second_opinion):
        arguments, environment = scan_command(tree, second_opinion, os.environ)
        finished = subprocess.run(arguments, env=environment, capture_output=True, text=True)
        if finished.returncode == 2:
            print(finished.stderr, file=sys.stderr)
            return Scan(2, {})
        return Scan(finished.returncode, json.loads(finished.stdout))


def untriaged(scan, records, repo, folder):
    """SkillSpector's recommendation counts dependency findings, so the verdict rests on the skill findings alone."""
    return unrecorded_findings(split_findings(scan.report)[1], records, repo, folder, scan.library_skills), unrecorded_skips(skipped_files(scan.report), records, repo, folder)


def held_reasons(scan, records, repo, folder):
    """Every finding and skipped file holds until a reviewed record names it; a partial scan that names no skipped file holds."""
    reasons = []
    findings, skips = untriaged(scan, records, repo, folder)
    if findings:
        reasons.append(f"{len(findings)} skill findings not yet triaged")
    if skips:
        reasons.append(f"{len(skips)} skipped files not yet triaged")
    completeness = scan.report["analysis_completeness"]
    if not completeness["is_complete"] and not skipped_files(scan.report):
        reasons.append(f"{completeness['status']} coverage with no skipped file named")
    return reasons


def report_untriaged(name, scan, records, repo, folder):
    passed = collections.Counter(issue["id"] for issue in split_findings(scan.report)[1] if names_a_skill_in_library(issue, records, scan.library_skills))
    for rule, count in sorted(passed.items()):
        print(f"{name}, passed by a reviewed condition: {count} {rule} findings name a skill inside the library")
    findings, skips = untriaged(scan, records, repo, folder)
    if findings or skips:
        print(f"{name}, not yet triaged:")
        for line in finding_lines(findings) + skip_lines(skips):
            print(f"  {line}")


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


def with_triaged_library(records, repo, commit, folder):
    """A library is its repo and the folder it lives in, so a new commit replaces its entry in place."""
    entry = {"repo": repo, "commit": commit, "folder": folder}
    libraries = [entry if (listed["repo"], listed["folder"]) == (repo, folder) else listed for listed in records["libraries"]]
    return records | {"libraries": libraries if entry in libraries else libraries + [entry]}


def parse(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repo", help="owner/name")
    parser.add_argument("commit", help="the full commit to install")
    parser.add_argument("--folder", help=f"the folder the library lives in, when it shares its repo, or {PLUGIN_LIST} to scan only the skill folders it publishes")
    parser.add_argument("--maintainer", help="the owner found in step 1; defaults to the repo's owner")
    parser.add_argument("--marketplace-commit", help="the full commit a marketplace picked; it is the one scanned")
    parser.add_argument("--declared-fork", action="store_true", help="the user chose this fork as the library")
    parser.add_argument("--second-opinion", action="store_true", help="also scan with the model stage through the local claude login")
    parser.add_argument("--records", type=pathlib.Path, default=RECORDS)
    return parser.parse_args(argv)


def main(argv, host, scanner):
    arguments = parse(argv)
    records = json.loads(arguments.records.read_text())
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
        report_untriaged(name, scan, records, arguments.repo, arguments.folder)
        reasons += held_reasons(scan, records, arguments.repo, arguments.folder)
    if reasons:
        print(f"HELD {arguments.repo} {scanned}: {'; '.join(reasons)}")
        return 1
    arguments.records.write_text(json.dumps(with_triaged_library(records, arguments.repo, scanned, arguments.folder), indent=2) + "\n")
    print(f"VETTED {arguments.repo} {scanned}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], provenance.CodeHostCli(), SkillSpectorCli()))
