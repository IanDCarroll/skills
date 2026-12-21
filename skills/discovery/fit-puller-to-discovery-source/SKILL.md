---
name: fit-puller-to-discovery-source
description: Turns a raw discovery run on a new source into a puller spec that fits the source and matches the existing pullers. Use when a ticket asks for a puller for a source the data set does not pull yet.
metadata:
  status: stub
---

# fit-puller-to-discovery-source

Stub.

Take an impression of how the source's data is shaped and behaves. Cut the puller to fit it, then make it meet the existing pullers flush. Each step does one task and ends in a decision log.

## Steps

1. [capture-discovery-source](../capture-discovery-source/SKILL.md)
2. [name-essentials](../name-essentials/SKILL.md)
3. [mask-data](../mask-data/SKILL.md)
4. [replace-copies](../replace-copies/SKILL.md)
5. [check-overlap](../check-overlap/SKILL.md)
6. [link-records](../link-records/SKILL.md)
7. [link-orphans](../link-orphans/SKILL.md)
8. [measure-coverage](../measure-coverage/SKILL.md)
9. [check-assumptions](../check-assumptions/SKILL.md)
10. [map-fields](../map-fields/SKILL.md)
11. [resolve-sources](../resolve-sources/SKILL.md)
12. [derive-fields](../derive-fields/SKILL.md)
13. [rank-fields](../rank-fields/SKILL.md)
14. [show-entity](../show-entity/SKILL.md)
15. [remove-noise](../remove-noise/SKILL.md)
16. [find-extras](../find-extras/SKILL.md)
17. [plan-refreshes](../plan-refreshes/SKILL.md)
18. [size-pulls](../size-pulls/SKILL.md)
19. [align-pullers](../align-pullers/SKILL.md)
20. [check-gaps](../check-gaps/SKILL.md)
21. [write-spec](../write-spec/SKILL.md)
22. [resolve-questions](../resolve-questions/SKILL.md)

[share-findings](../share-findings/SKILL.md) runs throughout: share each finding as soon as a step learns it.

## Loops

- When mask-data runs again (after an unmasking question is settled, or the rules widen), replace-copies runs after it.
- check-assumptions runs whenever a step leans on something not yet shown.
- Any step that cannot decide from the data passes the question to resolve-questions.

## May ask a person

Ask a person only for domain knowledge the data cannot give, before spending a shared system or budget, or about access and risk. Decide everything else from the data and record it in the decision log.

## Principles

- Capture the raw fact for every field. Choosing the useful fields comes later.
- Secrets stay masked, always.
- Essentials before de-noise: no step masks, drops or demotes an essential field without raising it first.
- Link orphans before calling them signals.
- Discovery designs, pullers cover: discovery samples enough to settle the design, and the puller covers the full range.
- Detect, don't assume: test each belief about the source against the data.
- Name values factually: say what was observed, not a verdict on it.
- Tell "none observed" apart from "unknown".
- Keep fields that carry a minority signal. Reject only values that are wrong.
- Share each finding as it is discovered.
- Before counting two sources as agreeing, check they do not share an upstream.
