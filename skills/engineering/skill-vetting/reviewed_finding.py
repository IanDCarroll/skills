"""Records a finding the user reviewed, a false positive or a real finding they accepted, so it stops holding that library.
The record keeps a SHA-256 of the flagged text, never the text, so changed text comes back for review.

reviewed_finding.py OWNER/NAME RULE FILE LINES --tree TREE --verdict {false_positive,accepted} --reason TEXT [--folder FOLDER] [--records FILE]"""
import argparse
import json
import pathlib
import sys

import read_units
import vetting


def flagged_texts(arguments, scanner):
    """An unknown reading is recorded by each unit it holds at its line; any other finding by its flagged text."""
    if arguments.rule != read_units.UNKNOWN:
        return [vetting.flagged_text(arguments.tree, arguments.rule, arguments.file, vetting.line_range(arguments.lines))]
    held = vetting.held_unit_texts(arguments.tree, arguments.file, vetting.line_range(arguments.lines).first, scanner)
    if not held:
        sys.exit(f"{arguments.file}:{arguments.lines} holds no unit SkillSpector gives up on; check the line the scan printed")
    return held


def main(argv, scanner):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repo", help="owner/name of the library the finding is in")
    parser.add_argument("rule", help="SkillSpector's rule, such as TM1")
    parser.add_argument("file", help="the flagged file, as the scan reports it")
    parser.add_argument("lines", help="the flagged line's number, or FIRST-LAST for a range, as the scan reports it")
    parser.add_argument("--tree", required=True, type=pathlib.Path, help="the library's folder in a clone at the scanned commit")
    parser.add_argument("--folder", help="the folder the library lives in, when it shares its repo")
    parser.add_argument("--verdict", required=True, choices=("false_positive", "accepted"), help="a false positive, or a real finding the user accepted")
    parser.add_argument("--reason", required=True, help="why the finding is a false positive, or why the user accepted it")
    parser.add_argument("--records", type=pathlib.Path, default=vetting.RECORDS)
    arguments = parser.parse_args(argv)
    records = json.loads(arguments.records.read_text())
    records["reviewed_findings"] += [{"repo": arguments.repo, "folder": arguments.folder, "rule": arguments.rule, "file": arguments.file, "lines": arguments.lines, "sha256": vetting.digest(text), "verdict": arguments.verdict, "reason": arguments.reason} for text in flagged_texts(arguments, scanner)]
    arguments.records.write_text(json.dumps(records, indent=2) + "\n")
    print(f"RECORDED {arguments.repo} {arguments.rule} {arguments.file} {arguments.verdict}: {arguments.reason}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], vetting.SkillSpectorCli()))
