"""Step 3: each whole file (no cutting), in-process, stock and with raised constants: complete or not, what it found, how long.

python raised.py SCRATCH MODE [FILTER]; MODE is stock, word (the two shell-word character budgets) or all (every character,
depth, step and count budget, times 4096).
"""
import json
import pathlib
import sys

import harness
import raised_constants

SCRATCH = pathlib.Path(sys.argv[1])
MODE = sys.argv[2]
FILES = [
    ("cursor_plugins/pstack", line.strip()) for line in (pathlib.Path(__file__).parent / "pstack_files.txt").read_text().split("\n") if line.strip()
] + [("NVIDIA_SkillSpector/skills", "skill-inspector/SKILL.md")]

WORD_BUDGETS = {"_ROOT_GLOB_COMMAND_CHARS": 8192 * raised_constants.FACTOR, "_SHELL_COMMAND_WORD_CHARS": 4096 * raised_constants.FACTOR}

raised_constants.import_all()
if MODE == "word":
    print(json.dumps({"patched": raised_constants.patch(WORD_BUDGETS)}), flush=True)
elif MODE == "all":
    print(json.dumps({"patched": len(raised_constants.patch(raised_constants.every_budget()))}), flush=True)

for library, path in FILES if len(sys.argv) < 4 else [f for f in FILES if sys.argv[3] in f[1]]:
    text = (SCRATCH / "clones" / library / path).read_text(encoding="utf-8")
    names = [pathlib.PurePath(path).name] + ([pathlib.PurePath(path).name + ".txt"] if path.endswith(".ts") else [])
    for name in names:
        report, seconds = harness.scan_text(name, text)
        print(json.dumps({"file": path, "as": name, "seconds": round(seconds, 2), "skips": harness.summary(report), "issues": harness.issues(report)}), flush=True)
