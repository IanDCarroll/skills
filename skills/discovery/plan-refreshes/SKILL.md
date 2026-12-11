---
name: plan-refreshes
description: Decides what each pull reads as new and when it re-reads old records. Use once the fields are settled.
metadata:
  status: stub
---

# plan-refreshes

Stub.

Work out from the data how far back records still change, and set what a recent pull reads and how often older records are re-read.

## Inputs

- The capture, with change times
- The fields and their sources

## Outputs

- A refresh plan: the window for new records and the re-read schedule, with the change ages that justify it
- Decision log

## May ask a person

Only before a plan that spends a shared budget beyond what is agreed. Decide everything else from the data and record it in the decision log.

## Principles

- Detect, don't assume: test each belief about the source against the data.
- Discovery designs, pullers cover: discovery samples enough to settle the design, and the puller covers the full range.
