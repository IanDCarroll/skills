"""Builds the reference baseline: the skill findings the reference libraries carry, each as a rule and a surface, and the kinds of file their scans skip.

baseline.py OWNER/NAME@COMMIT[:FOLDER] [...] [--output FILE]"""
import argparse
import json
import pathlib
import shutil
import sys
import tempfile
from dataclasses import dataclass

import provenance
import vetting


@dataclass
class Reference:
    repo: str
    commit: str
    folder: str | None = None
    maintainer: str | None = None


def reference(argument):
    """OWNER/NAME@COMMIT, with :FOLDER when the library shares its repo."""
    repo, _, rest = argument.partition("@")
    commit, _, folder = rest.partition(":")
    return Reference(repo, commit, folder or None)


def build(host, scanner, references, workdir):
    """No baseline at all when any reference fails its provenance check."""
    checks, matches, skip_kinds = [], set(), set()
    for index, reference in enumerate(references):
        library_workdir = workdir / str(index)
        library_workdir.mkdir()
        results, scans = vetting.vet(host, scanner, reference.repo, reference.commit, library_workdir, maintainer=reference.maintainer, folder=reference.folder)
        checks.append((reference, results))
        if not scans or scans[0].exit_code == 2:
            return checks, None
        matches |= {(finding["id"], finding["surface"]) for finding in vetting.split_findings(scans[0].report)[1]}
        skip_kinds |= {skip["reason_code"] for skip in vetting.skipped_files(scans[0].report)}
    findings = [{"rule": rule, "surface": surface} for rule, surface in sorted(matches)]
    libraries = [{"repo": reference.repo, "commit": reference.commit, "folder": reference.folder} for reference in references]
    return checks, {"reviewed": False, "libraries": libraries, "findings": findings, "skip_kinds": sorted(skip_kinds)}


def main(argv, host, scanner):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("references", nargs="+", type=reference, help="OWNER/NAME@COMMIT[:FOLDER]; the maintainer is the repo's owner")
    parser.add_argument("--output", type=pathlib.Path, default=vetting.REFERENCE_BASELINE)
    arguments = parser.parse_args(argv)
    with tempfile.TemporaryDirectory() as workdir:
        checks, built = build(host, scanner, arguments.references, pathlib.Path(workdir))
    for checked, results in checks:
        print(f"{checked.repo} {checked.commit}:")
        for result in results:
            provenance.report(result)
    if built is None:
        print("STOPPED: a reference failed its provenance check or SkillSpector could not finish its scan")
        return 1
    if arguments.output.exists():
        built["false_positives"] = json.loads(arguments.output.read_text()).get("false_positives", [])
    arguments.output.write_text(json.dumps(built, indent=2) + "\n")
    print(f"BUILT {arguments.output}: {len(built['findings'])} rule and surface pairs, {len(built['skip_kinds'])} kinds of skipped file, unreviewed until the user has reviewed every finding")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], provenance.CodeHostCli(), vetting.SkillSpectorCli(shutil.which("skillspector") or str(vetting.USER_LEVEL_INSTALL))))
