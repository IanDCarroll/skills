---
name: check-assumptions
description: Tests a belief about how a source works against the data before anything is built on it. Use whenever a step relies on something not yet shown.
metadata:
  status: stub
---

# check-assumptions

Stub.

List the beliefs the design rests on (where things run, which environments exist, how often things change) and check each against the capture. Record each as held, wrong or untestable.

## Inputs

- The beliefs, from the ticket, the team or earlier steps
- The capture

## Outputs

- Each belief with the evidence and a verdict
- Decision log

## May ask a person

When a belief cannot be tested from the data and a person can settle it. Decide everything else from the data and record it in the decision log.

## Principles

- Detect, don't assume: test each belief about the source against the data.
- Before counting two sources as agreeing, check they do not share an upstream.
