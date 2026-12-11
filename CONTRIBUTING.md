# Contributing

## Setup

After cloning, turn on the hooks and add your own deny-list:

```bash
git config core.hooksPath .githooks
cp .deny-list.example .deny-list
```

Put one term per line in `.deny-list`: client names, hosts, people, project keys. Lines are extended regular expressions, matched without regard to case. The file is gitignored, so the terms never reach this public repo.

## Work

Every piece of work after the first scaffold has a GitHub issue. Branch, open a pull request that closes the issue, and merge it once it passes CI and the deny-list check.

Commit subjects are plain and imperative, one line, sentence case, with the issue number at the end:

```
Add find-reuse first draft (#4)
```

Reasoning goes in the pull request, not the commit.

## Adding a skill

1. Make `skills/<bucket>/<name>/SKILL.md` with `name`, `description` and `metadata.status` in its front matter.
2. List it in the bucket's `README.md`.
3. Run `python3 scripts/check-skills.py`.
