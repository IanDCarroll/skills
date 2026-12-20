"""Scans the commit provenance approved with SkillSpector, after the provenance checks pass.

vetting.py REPO COMMIT [--folder FOLDER] [--maintainer OWNER] [--marketplace-commit COMMIT] [--declared-fork] [--second-opinion] [--records FILE]"""
import argparse
import collections
import fcntl
import hashlib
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
import read_in_pieces

HERE = pathlib.Path(__file__).resolve().parent
SCANNER = HERE / ".venv" / "bin" / "skillspector"
RECORDS = HERE / "triage-records.json"
FULL_COMMIT = re.compile(r"[0-9a-f]{40}")

LEFT_OUT = ("SKILLSPECTOR_PROVIDER", "LANGCHAIN_TRACING_V2", "LANGSMITH_TRACING")
DEPENDENCY_RULES = frozenset({"SC1", "SC4", "SC5", "SC6", "SC10"})
PLUGIN_LIST = ".claude-plugin/plugin.json"
NAMED_SKILL = re.compile(r"skills?/(?P<name>[^/\s]+)/SKILL\.md", re.IGNORECASE)
READ_AS_TEXT = frozenset({".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts"})
"""Cutting JavaScript or TypeScript breaks its parse, so their pieces are read as text."""
UNREAD_SEVERITY = "MEDIUM"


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


def digest(text):
    """What a record keeps of the flagged text: its SHA-256, so the records never carry a library's text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def unrecorded_findings(findings, records, repo, folder=None, library_skills=frozenset()):
    """A recorded finding is matched by library, rule, file and the SHA-256 of the whole text it flagged, so it survives a moved line
    and a new line carrying the same command holds; the library is its repo and the folder it lives in, so a record cannot match
    the same path in another folder. A reviewed category passes its rule in every library."""
    recorded = {(match["rule"], match["file"], match["sha256"]) for match in records["reviewed_findings"] if (match["repo"], match["folder"]) == (repo, folder)}
    allowed = {entry["rule"] for entry in records["categories"]}
    return [issue for issue in findings if issue["id"] not in allowed and (issue["id"], issue["location"]["file"], digest(issue["flagged_line"])) not in recorded and not names_a_skill_in_library(issue, records, library_skills)]


def skipped_files(report):
    """SkillSpector's own record of each file it could not fully inspect or left out of its scope, with its reason."""
    completeness = report["analysis_completeness"]
    return completeness["ledger_exceptions"] + completeness["scope_exclusions"]


def span_offsets(skip):
    diagnostic = skip.get("parser_diagnostic")
    return f" (characters {diagnostic['source_start_offset']} to {diagnostic['source_end_offset']})" if diagnostic else ""


def skip_lines(skips):
    return [f"{skip['path']}: {skip['reason_code']}, {skip['message']}{span_offsets(skip)}" for skip in skips]


def printed_lines(location):
    last = location.get("end_line", location["start_line"])
    return f"{location['start_line']}-{last}" if last != location["start_line"] else f"{location['start_line']}"


def finding_lines(findings):
    return [f"{issue['severity']} {issue['location']['file']}:{printed_lines(issue['location'])} {issue['id']}: {issue['finding']}" for issue in findings]


def file_text(tree, path):
    """Unconverted line endings, so SkillSpector's character offsets land where it reported them."""
    with (tree / path).open(encoding="utf-8", newline="") as file:
        return file.read()


def read_flagged_text(tree, report):
    """Each finding's whole flagged line, read from the scanned tree before it is gone. A finding is read and recorded at its start line,
    so one SkillSpector reports over several lines, or with no end, ends there too."""
    def at_start_line(issue):
        location = issue["location"]
        lines = read_in_pieces.LineRange(location["start_line"], location["start_line"])
        return issue | {"location": location | {"end_line": lines.last}, "flagged_line": flagged_lines(tree, location["file"], lines)}
    return report | {"issues": [at_start_line(issue) for issue in report["issues"]]}


def vet_issue(rule, severity, path, lines, evidence, flagged):
    return {"id": rule, "severity": severity, "location": {"file": path, "start_line": lines.first, "end_line": lines.last}, "finding": evidence, "surface": "skipped", "flagged_line": flagged}


def flagged_lines(tree, path, lines):
    return "\n".join(line.strip() for line in file_text(tree, path).splitlines()[lines.first - 1:lines.last])


def flagged_text(tree, rule, path, lines):
    """What a record of a finding keeps: its lines' text, or for an image, the text of its numbered part."""
    if rule in read_in_pieces.IMAGE_RULES:
        return read_in_pieces.image_parts((tree / path).read_bytes())[lines.first - 1].evidence
    return flagged_lines(tree, path, lines)


def line_range(lines):
    """A finding's line as the vet prints it: one number, or the first and last of a range."""
    first, _, last = lines.partition("-")
    return read_in_pieces.LineRange(int(first), int(last or first))


def read_text(tree, path, piece_scanner):
    """Cut at each parse limit, or halved while it fails closed on obfuscated instruction text; what stays unread is a finding."""
    name = read_in_pieces.piece_name(path, pathlib.PurePath(path).suffix in READ_AS_TEXT)
    reading = read_in_pieces.read(name, file_text(tree, path), piece_scanner)
    at = read_in_pieces.LineRange
    found = [vet_issue(finding.rule, finding.severity, path, at(finding.line, finding.line), finding.evidence, flagged_lines(tree, path, at(finding.line, finding.line))) for finding in reading.findings]
    unread = [vet_issue("UNREAD_LINE", UNREAD_SEVERITY, path, at(line.number, line.number), "a line no piece could read past its parse limit", flagged_lines(tree, path, at(line.number, line.number))) for line in reading.unread_lines]
    pieces = [vet_issue("UNREAD_PIECE", UNREAD_SEVERITY, path, lines, f"a piece of {read_in_pieces.LEAD_LINES} lines or fewer still fails closed on obfuscated instruction text", flagged_lines(tree, path, lines)) for lines in reading.obfuscated_leads]
    return found + unread + pieces


def read_image(tree, path, piece_scanner):
    """Each thing an image holds besides its pixels is a finding, numbered in the image as a line is in a file."""
    parts = read_in_pieces.image_parts((tree / path).read_bytes())
    return [vet_issue(part.rule, UNREAD_SEVERITY, path, read_in_pieces.LineRange(number, number), part.evidence, part.evidence) for number, part in enumerate(parts, 1)]


READERS = {"static_parse_limit": read_text, "obfuscated_instruction_text": read_text, "binary_content": read_image}
"""The vet's reader for each kind of skip SkillSpector reports."""


def read_skipped_files(tree, report, piece_scanner):
    """Each skipped file is read once by the reader for its kind, and each finding the library scan has not reported is added."""
    readings = dict.fromkeys((skip["path"], READERS[skip["reason_code"]]) for skip in skipped_files(report) if skip["reason_code"] in READERS)
    reported = {(issue["id"], issue["location"]["file"], issue["location"]["start_line"]) for issue in report["issues"]}
    read = [found for path, reader in readings for found in reader(tree, path, piece_scanner)]
    return report | {"issues": report["issues"] + [found for found in read if (found["id"], found["location"]["file"], found["location"]["start_line"]) not in reported]}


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
    pieces = read_in_pieces.PieceScanner(scanner)
    return results, [replace(scan, report=read_skipped_files(tree, read_flagged_text(tree, scan.report), pieces), library_skills=library_skills(tree)) if scan.exit_code != 2 else scan for scan in scans]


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
    return unrecorded_findings(split_findings(scan.report)[1], records, repo, folder, scan.library_skills)


def unreadable_skips(report):
    """A skipped file of a kind the vet has no reader for: nothing passes it, so a new kind of skip holds until the vet reads it."""
    return [skip for skip in skipped_files(report) if skip["reason_code"] not in READERS]


def held_reasons(scan, records, repo, folder):
    """Every finding holds until a reviewed record names it, a skipped file the vet cannot read holds, and so does a partial scan
    that names no skipped file."""
    reasons = []
    findings = untriaged(scan, records, repo, folder)
    if findings:
        reasons.append(f"{len(findings)} skill findings not yet triaged")
    unreadable = unreadable_skips(scan.report)
    if unreadable:
        reasons.append(f"{len(unreadable)} skipped files the vet cannot read ({', '.join(sorted({skip['reason_code'] for skip in unreadable}))})")
    completeness = scan.report["analysis_completeness"]
    if not completeness["is_complete"] and not skipped_files(scan.report):
        reasons.append(f"{completeness['status']} coverage with no skipped file named")
    return reasons


def report_untriaged(name, scan, records, repo, folder):
    passed = collections.Counter(issue["id"] for issue in split_findings(scan.report)[1] if names_a_skill_in_library(issue, records, scan.library_skills))
    for rule, count in sorted(passed.items()):
        print(f"{name}, passed by a reviewed condition: {count} {rule} findings name a skill inside the library")
    findings = untriaged(scan, records, repo, folder)
    if findings:
        print(f"{name}, not yet triaged:")
        for line in finding_lines(findings):
            print(f"  {line}")
    unreadable = unreadable_skips(scan.report)
    if unreadable:
        print(f"{name}, skipped files the vet cannot read:")
        for line in skip_lines(unreadable):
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
        if not unreadable_skips(scan.report):
            print(f"{name}: full coverage, each skipped file read by the vet")
    if dependency:
        print(f"{name}, dependency findings for the separate package check:")
        for line in finding_lines(dependency):
            print(f"  {line}")


def with_triaged_library(records, repo, commit, folder):
    """A library is its repo and the folder it lives in, so a new commit replaces its entry in place."""
    entry = {"repo": repo, "commit": commit, "folder": folder}
    libraries = [entry if (listed["repo"], listed["folder"]) == (repo, folder) else listed for listed in records["libraries"]]
    return records | {"libraries": libraries if entry in libraries else libraries + [entry]}


def record_triaged_library(path, repo, commit, folder):
    """Libraries are vetted in parallel, so the records are read again and written under a lock, keeping another run's entry."""
    with path.open("r+") as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        records = with_triaged_library(json.load(file), repo, commit, folder)
        file.seek(0)
        file.truncate()
        file.write(json.dumps(records, indent=2) + "\n")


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
    record_triaged_library(arguments.records, arguments.repo, scanned, arguments.folder)
    print(f"VETTED {arguments.repo} {scanned}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], provenance.CodeHostCli(), SkillSpectorCli()))
