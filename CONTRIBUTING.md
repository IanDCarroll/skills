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

## Working around an upstream tool

Every new workaround for an upstream tool comes with a canary pair for each upstream problem it answers: two unit-level tests with the same given and a different act.

- **Dependency behavior test:** calls the tool without the workaround and asserts what it does today, checking the general condition rather than one upstream fix. When it fails, its message says the problem is fixed at the source and names the adapter behavior test and the code path to remove.
- **Adapter behavior test:** calls the tool through the workaround and asserts the behavior we need.

The given is a fixture or a one-file reproduction: no network, no full install and no model tokens. Build the failure message with `fixed_at_the_source` from `tests/fixed_at_the_source.py`. Prove a new dependency behavior test once with a stand-in that behaves as if fixed, and see it fail with that message.

Each reader `skill-vetting` adds for a file type SkillSpector gives up on has four canary tests: the dependency on a clean sample and on a planted-danger sample, and our reader on the same two. Each sample makes SkillSpector give up by itself, so the dependency test cannot pass for the wrong reason, and a planted sample targets what SkillSpector misses in the span it gave up on (such as TM2, pipe to shell), not what its pattern rules still catch there.

Entries in `skills/engineering/skill-vetting/known-harmless.json` share one parameterized canary, which reads each entry's samples as a file of the entry's type. For an `our parser` entry, SkillSpector gives up on both samples, and our parser reads the clean one as known harmless and finds the planted danger. A `SkillSpector` entry is a regression guard: SkillSpector reads its clean sample and flags its planted one. When a problem is fixed at the source, flip the entry's `handled_by`.

Canaries for the skills CLI are in `tests/test_canaries_skills_cli.py` and run with the other tests. SkillSpector's scans take seconds each, so its canaries are in `tests/canary_skillspector.py` and run with the vet check:

```bash
scripts/install-scanner.sh
python3 -m unittest discover -s tests -p 'canary_*.py'
```

When a dependency behavior test fails:

1. Confirm with one full run: a real install or scan at the new lock.
2. Change the dependency behavior test to assert what the adapter behavior test asserts, so it stays as a guard against the problem coming back.
3. Remove the adapter behavior test and the code path its message names.
