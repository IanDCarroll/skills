"""Reads dependency-cruiser's JSON and lists two kinds of misplaced code:
entry scripts that other modules import, and modules used mostly from another
folder.

Usage: import-map.py CRUISE_JSON [ENTRY_HITS]
CRUISE_JSON is `depcruise --no-config -x node_modules -T json PATH` output.
ENTRY_HITS is `ast-grep scan ... --filter entry-point --json=stream PATH` output.
"""
import json
import posixpath
import sys
from collections import Counter


def local_modules(graph):
    for module in graph["modules"]:
        if module.get("coreModule") or module.get("couldNotResolve") or "node_modules" in module["source"]:
            continue
        yield module


def entry_files(stream):
    return {json.loads(line)["file"] for line in stream
            if line.strip() and json.loads(line).get("ruleId") == "entry-point"}


def entries_imported(graph, entries):
    return [(m["source"], sorted(m["dependents"])) for m in local_modules(graph)
            if m["source"] in entries and m["dependents"]]


def used_elsewhere(graph):
    found = []
    for module in local_modules(graph):
        if len(module["dependents"]) < 2:
            continue
        home = posixpath.dirname(module["source"])
        folder, count = Counter(posixpath.dirname(d) for d in module["dependents"]).most_common(1)[0]
        inside_home = folder == home or folder.startswith(home + "/")
        if not inside_home and count * 2 > len(module["dependents"]):
            found.append((module["source"], folder, count, len(module["dependents"])))
    return sorted(found)


if __name__ == "__main__":
    graph = json.load(open(sys.argv[1]))
    if len(sys.argv) > 2:
        print("Entry scripts imported by other modules:")
        for source, importers in entries_imported(graph, entry_files(open(sys.argv[2]))):
            print(f"  {source}  imported by  {', '.join(importers)}")
    print("Modules used mostly from another folder:")
    for source, folder, count, total in used_elsewhere(graph):
        print(f"  {source}  {count} of {total} importers are in {folder}")
