"""Step 5: per file that completes with the word budgets raised, the smallest _SHELL_COMMAND_WORD_CHARS that completes it, and
whether _ROOT_GLOB_COMMAND_CHARS must be raised too.

python min_value.py SCRATCH
"""
import json
import pathlib
import sys

import harness
import raised_constants

SCRATCH = pathlib.Path(sys.argv[1])
HERE = pathlib.Path(__file__).parent
raised_constants.import_all()
originals = raised_constants.originals(["_SHELL_COMMAND_WORD_CHARS", "_ROOT_GLOB_COMMAND_CHARS"])

completing = []
for line in (HERE / "raised-word.jsonl").read_text().splitlines():
    row = json.loads(line)
    if "file" in row and not row["skips"]:
        library = "NVIDIA_SkillSpector/skills" if row["file"].endswith("SKILL.md") else "cursor_plugins/pstack"
        completing.append((library, row["file"], row["as"]))


def complete(text, name, word, root_glob):
    raised_constants.restore(originals)
    raised_constants.patch({"_SHELL_COMMAND_WORD_CHARS": word, "_ROOT_GLOB_COMMAND_CHARS": root_glob})
    report, seconds = harness.scan_text(name, text)
    return not harness.skips(report), seconds


for library, path, name in completing:
    text = (SCRATCH / "clones" / library / path).read_text(encoding="utf-8")
    raised = 8192 * raised_constants.FACTOR
    low, high = 4096, len(text) + 1
    assert complete(text, name, high, raised)[0]
    while low + 1 < high:
        middle = (low + high) // 2
        if complete(text, name, middle, raised)[0]:
            high = middle
        else:
            low = middle
    word_alone, seconds = complete(text, name, high, 8192)
    print(json.dumps({"file": path, "as": name, "length": len(text), "minimum_word_chars": high, "root_glob_stock_ok": word_alone, "seconds": round(seconds, 2)}), flush=True)
