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

## Trunk-based or branching

Settle this once per session, before the first commit.

1. **Main branch**: `git symbolic-ref --short refs/remotes/origin/HEAD` without its `origin/` prefix, or `main` when that prints nothing.
2. **The opt-in**: `git config --type=bool claude.trunkBased`.
   - `true`: the repo is trunk-based. Commit to the main branch without asking.
   - `false`: the repo branches. Branch and open a draft change request without asking.
   - nothing (unset): read the history, below.
3. **The history**, when the opt-in is unset: `git log --first-parent --format='%h %p %s%n%b' -30 <main branch>`. A commit with two parents, or a squash commit whose subject or body names a change request by number, is a **merged change request**. The code host's CLI, listing merged change requests, settles a doubtful case.
   - Any merged change request: the repo branches. Branch and open a draft change request without asking.
   - Only direct commits: ask the user once whether the repo is trunk-based. On yes, ask them to run `git config claude.trunkBased true` themselves, then commit to the main branch. On no, branch, and mention that `git config claude.trunkBased false` saves the answer for later sessions.

The opt-in is the user's alone to set: the plugin's git hook blocks the agent from writing it, and blocks changes to the main branch while it is unset.

Done when you can say which of the two the repo is, and the evidence: the opt-in's value, or the history.

## Terms

Say **change request** for the general idea. When naming the code host's feature, use the host's own term: **merge request** on a host that calls it that, **pull request** on a host that calls it that. The host's CLI or web pages show which.

## Defaults

- **One branch per change request**: a spec and all its tickets share one branch and one change request, so a reviewer sees the whole change and can spot patterns across tickets; a standalone issue gets its own. Cut it from the main branch, name it short and descriptive, and carry the small cleanups found along the way.
- **Change requests stand alone**: each targets the main branch, so it merges on its own, never on top of another open change request.
- **Change requests open as drafts**: the person decides when one is ready for review and marks it ready themselves; the agent leaves it in draft.
- **Commit messages are one line**: a capital letter, then a present-tense verb, short and descriptive, such as `Add retry to the download step`.

## Rules the hook holds

The plugin's git hook (`hooks/guard-git.py`) holds the mechanical rules: hooks always run, force-pushes are the user's, and the main branch changes only in a clone that opts in. When it blocks a command, its message says what to do instead; do that.
