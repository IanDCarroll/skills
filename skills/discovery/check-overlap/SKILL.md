---
name: check-overlap
description: Decides, for records a new source shares with similar sources, whether each is a duplicate or different work. Use once the capture is masked.
metadata:
  status: stub
---

# check-overlap

Stub.

Match the new source's records against similar sources already pulled. For each overlap, decide from the data whether it is the same event seen twice or a different piece of work.

## Inputs

- The masked capture
- The similar sources already pulled

## Outputs

- Overlap counts by kind
- A duplicate or different-work call for each kind, with the evidence
- Decision log

## May ask a person

Only when the data cannot tell duplicate from different work and someone who knows the process can. Decide everything else from the data and record it in the decision log.

## Principles

- Before counting two sources as agreeing, check they do not share an upstream.
- Detect, don't assume: test each belief about the source against the data.
- Name values factually: say what was observed, not a verdict on it.
