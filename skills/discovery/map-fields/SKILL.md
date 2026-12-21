---
name: map-fields
description: Matches each field of the most similar existing entity to its equivalent in a new source, or marks it not applicable. Use after the records are linked.
metadata:
  status: stub
---

# map-fields

Stub.

Take the most similar entity already pulled and, field by field, find what in the new source carries the same meaning.

## Inputs

- The similar entity's fields
- The masked capture
- The essentials list

## Outputs

- A field map: matched, not applicable, or no direct source
- Decision log

## May ask a person

Only for domain knowledge about what a field means. Decide everything else from the data and record it in the decision log.

## Principles

- Essentials before de-noise: no step masks, drops or demotes an essential field without raising it first.
- Name values factually: say what was observed, not a verdict on it.
