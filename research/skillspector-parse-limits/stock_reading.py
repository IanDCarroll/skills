"""Step 1: the vet's reading of each file, in-process, naming the diagnostic of the piece that set each unread line aside.

With RAISE=word in the environment, the two shell-word budgets are raised first (step 6: does the vet's reading still set lines aside).
"""
import json
import os
import pathlib
import sys
import time

import harness
import raised_constants
import read_in_pieces

if os.environ.get("RAISE") == "word":
    raised_constants.import_all()
    raised_constants.patch({"_ROOT_GLOB_COMMAND_CHARS": 8192 * raised_constants.FACTOR, "_SHELL_COMMAND_WORD_CHARS": 4096 * raised_constants.FACTOR})

SCRATCH = pathlib.Path(sys.argv[1])
FILES = [
    ("cursor_plugins/pstack", line.strip()) for line in (pathlib.Path(__file__).parent / "pstack_files.txt").read_text().split("\n") if line.strip()
] + [("NVIDIA_SkillSpector/skills", "skill-inspector/SKILL.md")]
READ_AS_TEXT = {".ts"}

results = []
for library, path in FILES if len(sys.argv) < 3 else [f for f in FILES if sys.argv[2] in f[1]]:
    text = (SCRATCH / "clones" / library / path).read_text(encoding="utf-8")
    name = read_in_pieces.piece_name(path, pathlib.PurePath(path).suffix in READ_AS_TEXT)
    scanner = harness.RecordingScanner()
    started = time.perf_counter()
    reading = read_in_pieces.read(name, text, scanner)
    seconds = time.perf_counter() - started
    whole = scanner.pieces[0][1]
    unread = []
    for line in reading.unread_lines:
        setting_aside = [
            harness.summary(report) for piece, report, _ in scanner.pieces
            if line.text.endswith(piece.split("\n", 1)[0]) and 0 in read_in_pieces.piece_scan(report).parse_limits
        ]
        unread.append({"line": line.number, "length": len(line.text), "piece_diagnostics": setting_aside[:1]})
    results.append({
        "file": f"{library}/{path}", "name": name, "seconds": round(seconds, 2), "pieces": len(scanner.pieces),
        "whole_skips": harness.summary(whole), "unread": unread,
        "findings": [list(f) for f in reading.findings],
    })
    print(json.dumps(results[-1]), flush=True)
