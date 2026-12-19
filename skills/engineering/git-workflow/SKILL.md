---
name: git-workflow
description: Branches, commits and change requests that follow the repo's own conventions first. Use when creating a branch, writing a commit, or opening or updating a change request.
metadata:
  status: draft
---

# git-workflow

Every branch, commit and change request follows the conventions of the people and repos the work is for. This skill's defaults only fill the gaps they leave.

## Order of precedence

Read the sources in this order. Where two disagree, the higher one wins; a lower one only fills what the higher ones leave open.

1. **The repo's own conventions**:
   - its contributing guide and agent instructions (`CONTRIBUTING.md`, `AGENTS.md`, `CLAUDE.md`, or whatever the repo keeps);
   - its hooks (`git config core.hooksPath`, `.git/hooks`, a hook manager's config), which are the rules it enforces;
   - its recent history (`git log --oneline -20` on the main branch and on remote branches), which shows the commit message shape, branch names and how changes reach the main branch.
2. **The user's private preferences**: their own instructions and memory, outside the repo.
3. **This skill's defaults**, below.

Done when, before the first branch, commit or change request of the session, you can name the source behind each of: branch name, commit message shape, change request state and base branch.

## Terms

Say **change request** for the general idea. When naming the code host's feature, use the host's own term: **merge request** on a host that calls it that, **pull request** on a host that calls it that. The host's CLI or web pages show which.

## Defaults

- **One branch per change request**: a spec and all its tickets share one branch and one change request, so a reviewer sees the whole change and can spot patterns across tickets; a standalone issue gets its own. Cut it from the main branch, name it short and descriptive, and carry the small cleanups found along the way.
- **Change requests stand alone**: each targets the main branch, so it merges on its own, never on top of another open change request.
- **Change requests open as drafts**: the person decides when one is ready for review and marks it ready themselves; the agent leaves it in draft.
- **Commit messages are one line**: a capital letter, then a present-tense verb, short and descriptive, such as `Add retry to the download step`.
