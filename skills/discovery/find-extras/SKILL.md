---
name: find-extras
description: Finds useful fields a new source has that the similar entity lacks. Use after remove-noise.
metadata:
  status: stub
---

# find-extras

Stub.

Look through what is left for fields that would answer questions the data set cannot answer today.

## Inputs

- The capture, de-noised
- The similar entity's fields
- The metrics and questions in use

## Outputs

- Extra fields, each with the question it answers
- Decision log

## May ask a person

Only for domain knowledge about whether a question matters. Decide everything else from the data and record it in the decision log.

## Principles

- Keep fields that carry a minority signal. Reject only values that are wrong.
- Name values factually: say what was observed, not a verdict on it.
