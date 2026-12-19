"""Builds the reference baseline: the skill findings the reference libraries carry, each as a rule and a surface.

baseline.py OWNER/NAME@COMMIT[:FOLDER] [...] [--output FILE]"""
import pathlib
from dataclasses import dataclass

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
    checks, matches = [], set()
    for index, reference in enumerate(references):
        library_workdir = workdir / str(index)
        library_workdir.mkdir()
        results, scans = vetting.vet(host, scanner, reference.repo, reference.commit, library_workdir, maintainer=reference.maintainer, folder=reference.folder)
        checks.append((reference, results))
        if not scans or scans[0].exit_code == 2:
            return checks, None
        matches |= {(finding["id"], finding["surface"]) for finding in vetting.split_findings(scans[0].report)[1]}
    findings = [{"rule": rule, "surface": surface} for rule, surface in sorted(matches)]
    libraries = [{"repo": reference.repo, "commit": reference.commit, "folder": reference.folder} for reference in references]
    return checks, {"reviewed": False, "libraries": libraries, "findings": findings}
