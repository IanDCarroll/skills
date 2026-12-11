---
name: replace-copies
description: Swaps every shared copy of a capture for the masked one. Use after mask-data, and every time mask-data runs again.
metadata:
  status: stub
---

# replace-copies

Stub.

Find every place the unmasked capture went (shared folders, branches, artifacts, attachments) and replace it with the masked version, so no unmasked copy is left behind.

## Inputs

- The masked capture
- Where copies were shared

## Outputs

- Each copy replaced, or a list of the ones that could not be
- Decision log

## May ask a person

Before deleting or rewriting anything someone else owns, and about copies the agent cannot reach. Decide everything else from the data and record it in the decision log.

## Principles

- Secrets stay masked, always.
