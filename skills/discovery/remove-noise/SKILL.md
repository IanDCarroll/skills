---
name: remove-noise
description: Stops discovery recording fields that are clearly useless. Use after the entity has been reviewed.
metadata:
  status: stub
---

# remove-noise

Stub.

Drop fields that carry nothing (always empty, constant, pure formatting) from what discovery records. Keep anything with a minority signal.

## Inputs

- The capture
- The ranked field list
- The essentials list

## Outputs

- The fields dropped, each with the reason
- Decision log

## May ask a person

Never: noise is decided from the data. A field that looks like noise but is on the essentials list is raised instead.

## Principles

- Essentials before de-noise: no step masks, drops or demotes an essential field without raising it first.
- Keep fields that carry a minority signal. Reject only values that are wrong.
- Capture the raw fact for every field. Choosing the useful fields comes later.
