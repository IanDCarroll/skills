---
name: measure-coverage
description: Measures how much of each team's work a source actually sees. Use once records are linked.
metadata:
  status: stub
---

# measure-coverage

Stub.

For each team or area, count what share of its finished work leaves a trace in this source, so gaps are known and handed to the right place instead of read as low activity.

## Inputs

- Linked records
- The teams or areas and their finished work

## Outputs

- Coverage by team or area
- Gaps, each with where the work happens instead, if known
- Decision log

## May ask a person

Only for domain knowledge about how a team ships work the source does not see. Decide everything else from the data and record it in the decision log.

## Principles

- Tell "none observed" apart from "unknown".
- Name values factually: say what was observed, not a verdict on it.
- Detect, don't assume: test each belief about the source against the data.
