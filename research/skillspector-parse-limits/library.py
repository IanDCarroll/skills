"""Step 7: one whole library, in-process, stock or with the word budgets raised: time, skipped files, findings.

python library.py SCRATCH LIBRARY_FOLDER MODE OUTPUT_JSON
"""
import json
import pathlib
import sys

import harness
import raised_constants

SCRATCH, FOLDER, MODE, OUTPUT = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3], pathlib.Path(sys.argv[4])
raised_constants.import_all()
if MODE == "word":
    raised_constants.patch({"_ROOT_GLOB_COMMAND_CHARS": 8192 * raised_constants.FACTOR, "_SHELL_COMMAND_WORD_CHARS": 4096 * raised_constants.FACTOR})
report, seconds = harness.scan_tree(SCRATCH / "clones" / FOLDER)
OUTPUT.write_text(json.dumps(report))
skips = harness.skips(report)
print(json.dumps({
    "folder": FOLDER, "mode": MODE, "seconds": round(seconds, 1), "skips": len(skips),
    "skip_reasons": sorted({skip["reason_code"] for skip in skips}), "issues": len(report["issues"]),
}))
