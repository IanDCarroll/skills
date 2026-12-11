"""Lists function names defined in two or more files, from ast-grep's
named-function hits, so helpers written more than once stand out.

Usage: ast-grep scan -c sgconfig.yml --filter named-function --json=stream PATH \
         | python3 same-name.py [--ignore main,run]
Prints one line per name, most files first: the name, then each file:line.
"""
import argparse
import json
import sys
from collections import defaultdict


def group(stream, ignore=frozenset()):
    places = defaultdict(list)
    for line in stream:
        if not line.strip():
            continue
        hit = json.loads(line)
        if hit.get("ruleId") != "named-function":
            continue
        name = hit["metaVariables"]["single"]["NAME"]["text"]
        if name in ignore:
            continue
        places[name].append((hit["file"], hit["range"]["start"]["line"] + 1))
    shared = [(name, spots) for name, spots in places.items() if len({f for f, _ in spots}) > 1]
    shared.sort(key=lambda item: (-len({f for f, _ in item[1]}), item[0]))
    return [(name, [f"{f}:{n}" for f, n in sorted(spots)]) for name, spots in shared]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--ignore", default="", help="comma-separated names to skip, such as main")
    args = parser.parse_args()
    for name, spots in group(sys.stdin, ignore={n for n in args.ignore.split(",") if n}):
        print(f"{name}  " + "  ".join(spots))
