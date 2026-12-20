"""Step 4: the smallest set of raised constants that lets one whole file scan complete, found by bisecting the raise-everything set.

python narrow_budgets.py SCRATCH LIBRARY/PATH AS_NAME
"""

import json
import pathlib
import sys

import harness
import raised_constants

SCRATCH = pathlib.Path(sys.argv[1])
TEXT = (SCRATCH / "clones" / sys.argv[2]).read_text(encoding="utf-8")
NAME = sys.argv[3]

raised_constants.import_all()

budgets = raised_constants.every_budget()
originals = raised_constants.originals(budgets)


def complete_with(names):
    raised_constants.restore(originals)
    raised_constants.patch({name: budgets[name] for name in names})
    report, seconds = harness.scan_text(NAME, TEXT)
    return not harness.skips(report), report, seconds


assert complete_with(list(budgets))[0], "not complete even with every budget raised"
needed = sorted(budgets)
# Drop halves, then single names, while the scan stays complete.
chunk = len(needed) // 2
while chunk >= 1:
    index = 0
    while index < len(needed):
        trial = needed[:index] + needed[index + chunk:]
        if complete_with(trial)[0]:
            needed = trial
        else:
            index += chunk
    chunk //= 2
complete, report, seconds = complete_with(needed)
raised_constants.restore(originals)
stock = harness.scan_text(NAME, TEXT)[0]
print(json.dumps({
    "file": sys.argv[2], "as": NAME, "needed": {name: [originals_value, budgets[name]] for name, originals_value in ((n, raised_constants.original_value(originals, n)) for n in needed)},
    "complete": complete, "seconds": round(seconds, 2), "stock_skip": harness.summary(stock)[:1],
}))
