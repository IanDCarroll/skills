---
name: size-pulls
description: Checks page caps, rate budgets and job time limits against the volume a puller will read. Use after plan-refreshes.
metadata:
  status: stub
---

# size-pulls

Stub.

Estimate the calls and time a full pull and a recent pull will take, and compare them with every limit that applies.

## Inputs

- The refresh plan
- Volumes from the capture
- The source's page caps, rate budgets and job time limits

## Outputs

- Calls and run time for each kind of pull, against each limit
- Any change needed to fit
- Decision log

## May ask a person

Before a pull that would spend a shared budget or run past an agreed time. Decide everything else from the data and record it in the decision log.

## Principles

- Discovery designs, pullers cover: discovery samples enough to settle the design, and the puller covers the full range.
- Detect, don't assume: test each belief about the source against the data.
