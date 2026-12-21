---
name: rank-fields
description: Orders the mapped fields by what reports and metrics depend on. Use after derive-fields.
metadata:
  status: stub
---

# rank-fields

Stub.

Rank every field, essentials first, by how much the metrics and charts in use rely on it.

## Inputs

- The field map
- The essentials list
- The metrics and charts in use

## Outputs

- A ranked field list
- Decision log

## May ask a person

Only when the metrics in use cannot be found and a person knows them. Decide everything else from the data and record it in the decision log.

## Principles

- Essentials before de-noise: no step masks, drops or demotes an essential field without raising it first.
- Keep fields that carry a minority signal. Reject only values that are wrong.
