---
name: align-pullers
description: Makes a new puller behave like the existing ones and puts each forced difference in an adapter. Use when writing the puller's design.
metadata:
  status: stub
---

# align-pullers

Stub.

Run find-reuse, then check the new puller against the existing ones: how they page, retry, halt, resume, mask and stamp their records. Match them, and put each difference the source forces behind an adapter.

## Inputs

- The existing pullers
- The design so far

## Outputs

- The shared code to reuse
- Each forced difference and its adapter
- Decision log

## May ask a person

Only when moving code touches an area someone else owns. Decide everything else from the data and record it in the decision log.

## Principles

- Discovery designs, pullers cover: discovery samples enough to settle the design, and the puller covers the full range.
- Name values factually: say what was observed, not a verdict on it.
