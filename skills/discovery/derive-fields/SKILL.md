---
name: derive-fields
description: Works out how to calculate a field that has no direct source, and when. Use for fields map-fields marked as having no direct source.
metadata:
  status: stub
---

# derive-fields

Stub.

For each field with no direct source, find a way to compute it from what exists and decide whether that happens at pull time or after loading.

## Inputs

- Fields with no direct source
- The capture and the data set

## Outputs

- A derivation per field, with where it runs and how it was checked
- Decision log

## May ask a person

Only for domain knowledge the derivation depends on. Decide everything else from the data and record it in the decision log.

## Principles

- Essentials before de-noise: no step masks, drops or demotes an essential field without raising it first.
- Detect, don't assume: test each belief about the source against the data.
- Name values factually: say what was observed, not a verdict on it.
