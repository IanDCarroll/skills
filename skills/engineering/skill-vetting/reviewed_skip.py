"""Records a skipped file the user reviewed, so it stops holding that library.

reviewed_skip.py OWNER/NAME FILE REASON_CODE --reason TEXT [--span START END --tree TREE] [--folder FOLDER] [--records FILE]"""
import argparse
import json
import pathlib
import sys

import vetting


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repo", help="owner/name of the library the file is in")
    parser.add_argument("file", help="the skipped file, as the scan reports it")
    parser.add_argument("reason_code", help="SkillSpector's reason for skipping it, such as binary_content")
    parser.add_argument("--folder", help="the folder the library lives in, when it shares its repo")
    parser.add_argument("--reason", required=True, help="why the user judged the file safe unscanned")
    parser.add_argument("--span", nargs=2, type=int, metavar=("START", "END"), help="the character offsets of the span the parser reported, as the scan reports them")
    parser.add_argument("--tree", type=pathlib.Path, help="the library's folder in a clone at the scanned commit, to read the span from")
    parser.add_argument("--records", type=pathlib.Path, default=vetting.RECORDS)
    arguments = parser.parse_args(argv)
    records = json.loads(arguments.records.read_text())
    record = {"repo": arguments.repo, "folder": arguments.folder, "file": arguments.file, "reason_code": arguments.reason_code, "reason": arguments.reason}
    if arguments.span:
        record["span"] = vetting.span_text(arguments.tree, arguments.file, *arguments.span)
    records["reviewed_skips"].append(record)
    arguments.records.write_text(json.dumps(records, indent=2) + "\n")
    print(f"RECORDED {arguments.repo} {arguments.file} {arguments.reason_code}: {arguments.reason}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
