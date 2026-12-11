---
name: link-records
description: Connects each record of a new source to the commits, change requests and tickets already in the data set. Use after check-overlap.
metadata:
  status: stub
---

# link-records

Stub.

Join each record to what the data set already holds, by the strongest key available, and count what links and what does not.

## Inputs

- The masked capture
- The data set's existing entities and keys
- The essentials list

## Outputs

- Link rules, strongest key first
- Link coverage by kind
- The unlinked records, passed to link-orphans
- Decision log

## May ask a person

Only for domain knowledge about how records are supposed to relate. Decide everything else from the data and record it in the decision log.

## Principles

- Detect, don't assume: test each belief about the source against the data.
- Essentials before de-noise: no step masks, drops or demotes an essential field without raising it first.
