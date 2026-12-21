---
name: capture-discovery-source
description: Runs discovery on a source and saves the raw output as a compressed artifact. Use when a new source needs a puller and nothing has been captured from it yet.
metadata:
  status: stub
---

# capture-discovery-source

Stub.

Pull a representative sample of everything the source exposes, untouched, so later steps can decide what matters from the data itself.

## Inputs

- The source's role (issue tracker, CI/build server, code host, deploy tool, chat, wiki) and how to reach it
- The ticket asking for the puller

## Outputs

- A compressed capture of the raw output, kept out of version control
- A note of the window, volume and any calls that failed
- Decision log

## May ask a person

Before a capture that spends a shared rate budget or job time, or needs access not yet granted. Decide everything else from the data and record it in the decision log.

## Principles

- Capture the raw fact for every field. Choosing the useful fields comes later.
- Secrets stay masked, always.
- Discovery designs, pullers cover: discovery samples enough to settle the design, and the puller covers the full range.
