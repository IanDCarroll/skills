---
name: name-essentials
description: Names the fields that matter most for a new source's entity before anything is masked or de-noised. Use right after capture-discovery-source.
metadata:
  status: stub
---

# name-essentials

Stub.

Names the fields that matter most before anything is masked or de-noised, so later steps cannot lose them.

## Inputs

- The capture
- The ticket asking for the puller
- The existing pullers and schema
- The metrics and charts in use
- The source's documentation

## Steps

1. **Research.** Read the ticket, the existing pullers and schema, the metrics and charts in use, and the source's docs, to see what is used and how.
2. **Propose** three kinds of field:
   - identity fields, which say what one record is;
   - link fields, which join it to other entities;
   - metric-input fields, which the metrics in use depend on.

   Mark each one confirmed, candidate or to-discover. If the capture already shows a field, flag it straight away.
3. **Fill gaps with a starter set.** Where the research finds nothing better, use the DORA metrics: lead time, deployment frequency, change failure rate and time to restore. Map them by role, for example the change identifier and the deployed-at time.
4. **Confirm the list with the person** before mask-data runs.

## Outputs

- The essentials list: each field, its kind, its status and the evidence for it
- Decision log

## May ask a person

Confirming the list is required. Beyond that, ask only for domain knowledge the research cannot give.

## Principles

- Essentials before de-noise: no step masks, drops or demotes an essential field without raising it first.
- Detect, don't assume: test each belief about the source against the data.
- Tell "none observed" apart from "unknown".

check-gaps later confirms that no essential is still to-discover.
