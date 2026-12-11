---
name: show-entity
description: Shows a proposed entity in one ranked view for a person to review. Use after rank-fields.
metadata:
  status: stub
---

# show-entity

Stub.

Present the entity's identity, link and remaining fields, most important first, with a count beside each list and factual names that follow the data set's conventions.

## Inputs

- The ranked field list
- The data set's naming conventions

## Outputs

- One reviewable view of the entity
- Names changed during review, with the reason
- Decision log

## May ask a person

This step is a review: the person's comments on the entity are its input.

## Principles

- Name values factually: say what was observed, not a verdict on it.
- Essentials before de-noise: no step masks, drops or demotes an essential field without raising it first.
