---
name: link-orphans
description: Finds a parent for each record left unlinked, wherever code can. Use after link-records.
metadata:
  status: stub
---

# link-orphans

Stub.

Work through the unlinked records and find, in code, a way to link each kind: a secondary key, a parent's key, a naming rule, a time window. Whatever stays unlinked is then a real signal.

## Inputs

- The unlinked records from link-records
- The masking report, so a masked key is not mistaken for a missing one

## Outputs

- New link rules
- The records still unlinked, by kind, each kind named as a signal with what it may mean
- Decision log

## May ask a person

Only for domain knowledge about why a kind of record has no parent. Decide everything else from the data and record it in the decision log.

## Principles

- Link orphans before calling them signals.
- Name values factually: say what was observed, not a verdict on it.
- Tell "none observed" apart from "unknown".
