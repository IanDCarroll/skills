"""Scans the commit provenance approved with SkillSpector, after the provenance checks pass.

vetting.py REPO COMMIT [--folder FOLDER] [--maintainer OWNER] [--marketplace-commit COMMIT] [--declared-fork] [--second-opinion] [--export EXPORT] [--records FILE]"""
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
from typing import NamedTuple

import extract_units
import plugin_list
import provenance
import read_hooks
import read_images
import read_units
import reviewed
from short_environment import short_environment

HERE = pathlib.Path(__file__).resolve().parent
SCANNER = HERE / ".venv" / "bin" / "skillspector"
RECORDS = reviewed.FILE
FULL_COMMIT = re.compile(r"[0-9a-f]{40}")

CLAUDE_LOGIN = ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN")
"""What the second opinion's claude_cli provider adds, by name, to log in."""
DEPENDENCY_RULES = frozenset({"SC1", "SC4", "SC5", "SC6", "SC10"})
NAMED_SKILL = re.compile(r"skills?/(?P<name>[^/\s]+)/SKILL\.md", re.IGNORECASE)
IMAGE_SEVERITY = "MEDIUM"


def named(environment, names):
    return {name: environment[name] for name in names if name in environment}


def scan_command(tree, second_opinion, environment):
    short = short_environment(environment)
    if second_opinion:
        return [str(SCANNER), "scan", "--format", "json", "--", str(tree)], short | named(environment, CLAUDE_LOGIN) | {"SKILLSPECTOR_PROVIDER": "claude_cli"}
    return [str(SCANNER), "scan", "--format", "json", "--no-llm", "--", str(tree)], short


def split_findings(report):
    """Unpinned, vulnerable, abandoned, look-alike and redirected packages belong to the separate package check, and a skipped
    file's reading that passes is no finding."""
    dependency = [issue for issue in report["issues"] if issue["id"] in DEPENDENCY_RULES]
    skill = [issue for issue in report["issues"] if issue["id"] not in DEPENDENCY_RULES | read_units.PASSING]
    return dependency, skill


def passed_readings(report):
    return [issue for issue in report["issues"] if issue["id"] in read_units.PASSING]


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
    recorded = {(match["rule"], match["file"], match["sha256"]) for match in records["findings"] if (match["repo"], match["folder"]) == (repo, folder)}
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
    return [f"{issue['severity']} {reading_lines([issue])[0]}" for issue in findings]


def reading_lines(readings):
    return [f"{issue['location']['file']}:{printed_lines(issue['location'])} {issue['id']}: {issue['finding']}" for issue in readings]


def file_text(tree, path):
    """Unconverted line endings, so SkillSpector's character offsets land where it reported them."""
    with (tree / path).open(encoding="utf-8", newline="") as file:
        return file.read()


def read_flagged_text(tree, report):
    """Each finding's whole flagged line, read from the scanned tree before it is gone. A finding is read and recorded at its start line, or over a whole document,
    so one SkillSpector reports over several lines, or with no end, ends there too."""
    def at_start_line(issue):
        location = issue["location"]
        lines = whole_document_lines(tree, issue) or LineRange(location["start_line"], location["start_line"])
        found = read_units.evidence(issue["id"], issue["finding"], file_text(tree, location["file"])) if issue["id"] == read_units.HIDDEN_CHARACTER_RULE else issue["finding"]
        return issue | {"location": location | {"end_line": lines.last}, "flagged_line": flagged_lines(tree, location["file"], lines), "finding": found}
    return report | {"issues": [at_start_line(issue) for issue in report["issues"]]}


class LineRange(NamedTuple):
    first: int
    last: int


def whole_document_lines(tree, issue):
    """SkillSpector reports a finding on a whole document at its line 1 with the document's path as the evidence; it is read
    over every line, so any edit to the document holds it again."""
    location = issue["location"]
    if location["start_line"] != 1 or issue["finding"] not in (location["file"], f"document:{location['file']}"):
        return None
    return LineRange(1, len(file_text(tree, location["file"]).splitlines()))


def vet_issue(rule, severity, path, lines, evidence, flagged):
    return {"id": rule, "severity": severity, "location": {"file": path, "start_line": lines.first, "end_line": lines.last}, "finding": evidence, "surface": "skipped", "flagged_line": flagged}


def flagged_lines(tree, path, lines):
    return "\n".join(line.strip() for line in file_text(tree, path).splitlines()[lines.first - 1:lines.last])


def flagged_text(tree, rule, path, lines):
    """The text a record's SHA-256 is taken of: its lines' text, or for an image, the text of its numbered part."""
    if rule in read_images.IMAGE_RULES:
        return read_images.image_parts((tree / path).read_bytes())[lines.first - 1].evidence
    return flagged_lines(tree, path, lines)


def line_range(lines):
    """A finding's line as the vet prints it: one number, or the first and last of a range."""
    first, _, last = lines.partition("-")
    return LineRange(int(first), int(last or first))


def line_at(text, offset):
    return text.count("\n", 0, offset) + 1


def whole_file(tree, path):
    """A file SkillSpector gave up on anywhere is read whole, since it reports only one give-up per file."""
    text = file_text(tree, path)
    return LineRange(1, line_at(text, max(0, len(text) - 1)))


def text_span(tree, path):
    """The file's units by our reader for its type; a file type with no reader is its whole text as one unit."""
    text = file_text(tree, path)
    reader, units = extract_units.reader_for(path, text)
    return read_units.Span(reader, 1, units(text) if units else [extract_units.Unit(1, text)])


def held_unit_texts(tree, path, line, scanner):
    """The text of each unit found at a line that SkillSpector still gives up on: what an unknown reading's record is keyed to."""
    span = text_span(tree, path)
    [held] = read_units.held_units([span._replace(units=[unit for unit in span.units if unit.line == line])], scanner, read_units.load_known_harmless())
    return [unit.text for unit in held]


def read_texts(tree, skips, scanner):
    """Every span SkillSpector gave up on, read in one batched scan of their units; each outcome is a finding the vet reports."""
    paths = list(dict.fromkeys(skip["path"] for skip in skips))
    read = read_units.read_spans([text_span(tree, path) for path in paths], scanner, read_units.load_known_harmless())
    return [issue for path, outcomes in zip(paths, read) for issue in outcome_issues(tree, path, outcomes)]


def outcome_issues(tree, path, outcomes):
    """A passing reading covers the whole file; a finding or an unknown is at its line, an unknown keyed to its unit's text."""
    issues = []
    for outcome in outcomes:
        at = whole_file(tree, path) if outcome.rule in read_units.PASSING else LineRange(outcome.line, outcome.line)
        issues.append(vet_issue(outcome.rule, outcome.severity, path, at, outcome.evidence, outcome.text if outcome.rule == read_units.UNKNOWN else flagged_lines(tree, path, at)))
    return issues


def read_reviewed_file(tree, path, report, scanner):
    """The own library's reviewed file is read by its strict schema in place of SkillSpector: its shape is checked, failing loudly,
    and only its prose, the reasons and the constructs' matches, is scanned."""
    text = file_text(tree, path)
    reviewed.check(reviewed.parsed(text))
    [outcomes] = read_units.read_spans([read_units.Span("reviewed-file", 1, reviewed.prose_units(text))], scanner, read_units.load_known_harmless())
    return report | {"issues": [issue for issue in report["issues"] if issue["location"]["file"] != path] + outcome_issues(tree, path, outcomes)}


def read_image(tree, path):
    """Each thing an image holds besides its pixels is a finding, numbered in the image as a line is in a file."""
    parts = read_images.image_parts((tree / path).read_bytes())
    return [vet_issue(part.rule, IMAGE_SEVERITY, path, LineRange(number, number), part.evidence, part.evidence) for number, part in enumerate(parts, 1)]


TEXT_SKIPS = frozenset({"static_parse_limit", "obfuscated_instruction_text"})
IMAGE_SKIPS = frozenset({"binary_content"})
READ_KINDS = TEXT_SKIPS | IMAGE_SKIPS
"""The kinds of skip the vet reads: text SkillSpector gave up on, by our reader for the file's type, and images by their format."""


def read_skipped_files(tree, report, scanner, read_already=None):
    """Each skipped file is read by the reader for its kind, unless the vet has read it already, and each finding the library scan
    has not reported is added."""
    skips = [skip for skip in skipped_files(report) if skip["path"] != read_already]
    reported = {(issue["id"], issue["location"]["file"], issue["location"]["start_line"]) for issue in report["issues"]}
    read = read_texts(tree, [skip for skip in skips if skip["reason_code"] in TEXT_SKIPS], scanner)
    read += [found for path in dict.fromkeys(skip["path"] for skip in skips if skip["reason_code"] in IMAGE_SKIPS) for found in read_image(tree, path)]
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
    """A library built from plugin.json is the skill folders it publishes, copied at their paths in the repo; any other library is its folder.
    A published folder that resolves outside the repo, through a link, is refused before anything is copied."""
    if folder != plugin_list.PATH:
        return checkout / (folder or "")
    published = workdir / "published"
    paths = plugin_list.published_folders((checkout / folder).read_text())
    for path in paths:
        if not (checkout / path).resolve().is_relative_to(checkout.resolve()):
            raise plugin_list.Unpublishable(f"{plugin_list.PATH} publishes '{path}', which links outside the library")
    for path in paths:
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
    try:
        tree = library_tree(provenance.tree_at(host, repo, marketplace_commit or commit, scanned), folder, workdir)
    except plugin_list.Unpublishable as refused:
        return results + [provenance.Result("published folders", False, str(refused))], []
    return results, scan_tree(scanner, tree, second_opinion)


def scan_tree(scanner, tree, second_opinion=False, reviewed_file=None):
    """The library scan, then the vet's reading of every file it skipped, and of the own library's reviewed file when it is named."""
    scans = [scanner(tree, second_opinion=False)]
    if second_opinion:
        scans.append(scanner(tree, second_opinion=True))
    return [replace(scan, report=read_tree(tree, scan.report, scanner, reviewed_file), library_skills=library_skills(tree)) if scan.exit_code != 2 else scan for scan in scans]


def read_tree(tree, report, scanner, reviewed_file):
    flagged = read_flagged_text(tree, report)
    if not (reviewed_file and (tree / reviewed_file).is_file()):
        return read_unread_kinds(tree, read_skipped_files(tree, flagged, scanner))
    return read_unread_kinds(tree, read_skipped_files(tree, read_reviewed_file(tree, reviewed_file, flagged, scanner), scanner, read_already=reviewed_file))


def scanned_files(tree, report):
    """Each regular file in the tree that SkillSpector kept in its scope."""
    excluded = {skip["path"] for skip in report["analysis_completeness"]["scope_exclusions"]}
    return frozenset(path.relative_to(tree).as_posix() for path in tree.rglob("*") if path.is_file() and not path.is_symlink()) - excluded


def link_target(tree, path, scanned):
    """What a link resolves to, when it is a regular file inside the tree that SkillSpector scanned; SkillSpector never follows a link."""
    link = tree / path
    if not link.is_symlink():
        return None
    target = link.resolve()
    if not target.is_relative_to(tree.resolve()):
        return None
    relative = target.relative_to(tree.resolve()).as_posix()
    return relative if relative in scanned else None


def root_links_read(tree, scanned):
    """SkillSpector reports a symlinked entry at the tree's root as a read error at SKILL.md, giving neither the link nor the stage's
    name in its JSON; with no SKILL.md at the root, the error can only be a root link's, so it passes when every root link does."""
    links = [child.name for child in tree.iterdir() if child.is_symlink()]
    if (tree / "SKILL.md").exists() or (tree / "SKILL.md").is_symlink() or not links or not all(link_target(tree, link, scanned) for link in links):
        return ""
    return f"the read error of the links at the root ({', '.join(sorted(links))}), each to a file the scan read"


def unread_kind_reading(tree, skip, scanned):
    """What the vet read of a skip of a kind it has no reader for in read_skipped_files, or nothing when it still holds."""
    if skip["reason_code"] == "not_regular_file":
        target = link_target(tree, skip["path"], scanned)
        return f"a link to {target}, which the scan read" if target else ""
    if skip["reason_code"] == "read_error" and skip["path"] == "SKILL.md":
        return root_links_read(tree, scanned)
    if skip["reason_code"] == "opaque_content" and skip.get("analyzers") == ["bundled_execution_surface"] and (tree / skip["path"]).is_file():
        return "" if read_hooks.held(file_text(tree, skip["path"]), tree, scanned) else "every hook runs a script the scan read"
    return ""


def read_unread_kinds(tree, report):
    """Each skip the vet reads here is passed with what it read, and listed as read so it no longer holds."""
    scanned = scanned_files(tree, report)
    read = [(skip, unread_kind_reading(tree, skip, scanned)) for skip in skipped_files(report) if skip["reason_code"] not in READ_KINDS]
    passed = [(skip, said) for skip, said in read if said]
    issues = [vet_issue(read_units.COMPLETE, None, skip["path"], LineRange(1, 1), said, "") for skip, said in passed]
    return report | {"issues": report["issues"] + issues, "read_by_the_vet": [[skip["path"], skip["reason_code"]] for skip, _ in passed]}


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
    """A skipped file of a kind the vet has no reader for, or did not pass: nothing passes it, so a new kind of skip holds until the vet
    reads it."""
    read = report.get("read_by_the_vet", [])
    return [skip for skip in skipped_files(report) if skip["reason_code"] not in READ_KINDS and [skip["path"], skip["reason_code"]] not in read]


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
    passed = passed_readings(scan.report)
    if passed:
        print(f"{name}, {len(passed)} skipped spans read and passed:")
        for line in reading_lines(passed):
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
    parser.add_argument("--folder", help=f"the folder the library lives in, when it shares its repo, or {plugin_list.PATH} to scan only the skill folders it publishes")
    parser.add_argument("--maintainer", help="the owner found in step 1; defaults to the repo's owner")
    parser.add_argument("--marketplace-commit", help="the full commit a marketplace picked; it is the one scanned")
    parser.add_argument("--declared-fork", action="store_true", help="the user chose this fork as the library")
    parser.add_argument("--second-opinion", action="store_true", help="also scan with the model stage through the local claude login")
    parser.add_argument("--export", type=pathlib.Path, help="your own library's export at COMMIT, already compared with its remote: scanned and read as any library, with no provenance checks and no entry in libraries")
    parser.add_argument("--records", type=pathlib.Path, default=RECORDS)
    return parser.parse_args(argv)


def main(argv, host, scanner):
    arguments = parse(argv)
    records = reviewed.load(arguments.records)
    if arguments.export:
        results, scans = [], scan_tree(scanner, arguments.export, arguments.second_opinion, reviewed.IN_THIS_REPO)
    else:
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
    if not arguments.export:
        record_triaged_library(arguments.records, arguments.repo, scanned, arguments.folder)
    print(f"VETTED {arguments.repo} {scanned}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], provenance.CodeHostCli(), SkillSpectorCli()))
