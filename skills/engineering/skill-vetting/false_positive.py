"""Records a finding the user judged a false positive, so it stops holding that library.

false_positive.py OWNER/NAME RULE FILE FINDING --reason TEXT [--folder FOLDER] [--records FILE]"""
import argparse
import json
import pathlib
import sys

import vetting


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repo", help="owner/name of the library the finding is in")
    parser.add_argument("rule", help="SkillSpector's rule, such as TM1")
    parser.add_argument("file", help="the flagged file, as the scan reports it")
    parser.add_argument("finding", help="the flagged evidence, exactly as the scan reports it")
    parser.add_argument("--folder", help="the folder the library lives in, when it shares its repo")
    parser.add_argument("--reason", required=True, help="why the user judged it a false positive")
    parser.add_argument("--records", type=pathlib.Path, default=vetting.RECORDS)
    arguments = parser.parse_args(argv)
    records = json.loads(arguments.records.read_text())
    record = {"repo": arguments.repo, "folder": arguments.folder, "rule": arguments.rule, "file": arguments.file, "finding": arguments.finding, "reason": arguments.reason}
    records["false_positives"].append(record)
    arguments.records.write_text(json.dumps(records, indent=2) + "\n")
    print(f"RECORDED {arguments.repo} {arguments.rule} {arguments.file}: {arguments.reason}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
