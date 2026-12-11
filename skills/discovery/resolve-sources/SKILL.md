---
name: resolve-sources
description: Chooses, for a field more than one source can fill, which source to use. Use after map-fields.
metadata:
  status: stub
---

# resolve-sources

Stub.

Where several sources carry the same field, pick the most complete and accurate first, then the simplest to query, and say why.

## Inputs

- The field map
- The candidate sources for each field

## Outputs

- A chosen source per field, with completeness and accuracy measured
- Decision log

## May ask a person

Only when sources disagree and the data cannot say which is right. Decide everything else from the data and record it in the decision log.

## Principles

- Before counting two sources as agreeing, check they do not share an upstream.
- Detect, don't assume: test each belief about the source against the data.
