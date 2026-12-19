---
name: coding-standards
description: A default set of coding standards, drafted into a repo that has none and compared with a repo's own. Use when writing, testing, reviewing or documenting code, or when a repo's coding standards are missing or differ from the defaults.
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

## 3. Compare the repo's standards with the defaults

In a repo with its own standards, read them, then walk [DEFAULTS.md](./DEFAULTS.md) section by section and rule by rule. **Checks** and **Gaps** are templates for step 2, not rules; compare the harness parts above them. Sort every rule into one list:

- **Alike**: both cover it the same way. One line naming the rule.
- **Differs**: both cover it, differently. Quote the repo's version and the default's side by side.
- **Missing**: a default the repo's standards lack. Mark each with a warning, such as `Warning: no bug-fix loop`.
- **The repo's own**: a rule only the repo has. List it as the repo's own, with no warning.

Comparing is read-only: the repo and its standards stay as they are. Show the user the lists.

Done when every rule in the defaults and every rule in the repo's standards sits in exactly one list.

## 4. Work to the repo's standards

The repo's standards are the rules for the work. The defaults fill only what they leave open.
