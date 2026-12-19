---
name: coding-standards
description: A default set of coding standards, and a CODING_STANDARDS.md drafted from them for a repo that has none. Use when writing, testing, reviewing or documenting code, or when a repo has no coding standards.
metadata:
  status: draft
---

# coding-standards

Every repo carries its own coding standards, so a reviewer and an agent read the same rules from the repo itself. [DEFAULTS.md](./DEFAULTS.md) holds this skill's defaults: testing, design, error handling, code style, verification, the repo harness and documentation.

## 1. Find the repo's standards

Look for the repo's own coding standards: a `CODING_STANDARDS.md`, or a standards section in its contributing guide, agent instructions (`AGENTS.md`, `CLAUDE.md`) or `docs/`. Lint, format and type-check configs are checks, not standards; note them for step 2.

Done when you can name the file and section that holds the repo's standards, or say the repo has none.

## 2. Draft standards for a repo that has none

1. Copy [DEFAULTS.md](./DEFAULTS.md) to `CODING_STANDARDS.md` at the repo root.
2. Fill its **Checks** section from the repo itself: each check the repo runs (from its package scripts, task runner, hook config and CI config) gets one bullet, one sentence naming the command and its config file.
3. List each part of the repo harness the repo lacks (tests, static analysis, commit hooks, CI guards) under **Gaps**, as a ticket to propose. Leave the missing tools out of **Checks**.
4. Add one line to the repo's agent instructions pointing at `CODING_STANDARDS.md`, so every session reads it before writing code.
5. Hand the draft to the user to review, on a branch per the `git-workflow` skill.

Done when `CODING_STANDARDS.md` names only checks the repo really runs, every missing harness part is under **Gaps**, and the user has the draft to review.

## 3. Work to the repo's standards

In a repo with its own standards, those are the rules for the work. The defaults fill only what the repo's standards leave open.
