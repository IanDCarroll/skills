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
3. Run `python3 scripts/check_skills.py`.

### Building on another library's skills

A skill that runs another library's skills with its own changes declares that library in `metadata.builds-on`: the library's source as `skills-lock.json` names it, a colon, then the skills of it the skill uses, separated by commas.

```yaml
metadata:
  status: draft
  builds-on: "mattpocock/skills: implement-spec, tdd, code-review"
```

The Agent Skills spec has no field for a dependency, and its `metadata` is a map of strings to strings, so the declaration is one quoted string. The commit stays in `skills-lock.json`. `scripts/check_skills.py` fails when the declared source is not in the lock, and `scripts/cross_library_references.py` treats the skill's references to the skills it names as intended, with no verdict to record.

## Reviewing references to another library's skills

A skill can refer to another skill by a relative link to its `SKILL.md`, as `/name`, or as "the **name** skill". The reference lands on whatever skill is installed under that name, which may come from another library, as when a renamed library still names its old names. `scripts/cross_library_references.py` finds each reference that reaches another library's skill, by the `skills-lock.json` source of each side, and fails until the reference has a reviewed verdict, unless it reaches a skill the referring skill declares in `metadata.builds-on`. `scripts/install_skills.py` prints the command that runs it when an install or restore is done. CI's `skills-lock` job runs it as its own step after the restore, and the SessionStart hook `hooks/check-installed-skills.py` runs it and warns about each unreviewed reference. The installed text is never rewritten, since the skills CLI's hash checks would then report it as modified.

Run it on the current install:

```bash
python3 scripts/cross_library_references.py
```

Review each reference it prints, then record the verdict with the command it prints:

```bash
python3 scripts/cross_library_references.py record poteto-help/SKILL.md 83 --verdict intended --reason "why"
```

`intended` means the other library's skill is the one meant; `accepted` means it is not, and you accept that. The record goes into `cross-library-references.json` with the reference's file, line, form, target and a SHA-256 of the line, never the text, so a new or changed reference holds until it is reviewed again.

## Working around an upstream tool

Every new workaround for an upstream tool comes with a canary pair for each upstream problem it answers: two unit-level tests with the same given and a different act.

- **Dependency behavior test:** calls the tool without the workaround and asserts what it does today, checking the general condition rather than one upstream fix. When it fails, its message says the problem is fixed at the source and names the adapter behavior test and the code path to remove.
- **Adapter behavior test:** calls the tool through the workaround and asserts the behavior we need.

The given is a fixture or a one-file reproduction: no network, no full install and no model tokens. Build the failure message with `fixed_at_the_source` from `tests/fixed_at_the_source.py`. Prove a new dependency behavior test once with a stand-in that behaves as if fixed, and see it fail with that message.

Each reader `skill-vetting` adds for a file type SkillSpector gives up on has a clean sample and a planted sample for each finding type the reader must catch, at least SC2 (a pattern rule) and TM2 (a rule that does not run where SkillSpector gave up), since each is a different path. Each sample is its own pair of tests: the dependency side asserts SkillSpector gives up on the sample, and our side asserts the clean sample passes and each planted sample gives its own finding. Each sample makes SkillSpector give up by itself, so the dependency test cannot pass for the wrong reason. Where SkillSpector misses a planted finding in the span it gave up on (TM2 in XML and TypeScript), the dependency side asserts that too. A file with two give-ups has its own canary: SkillSpector reports one of them, and the vet reads both.

Entries in the `constructs` of `skills/engineering/skill-vetting/reviewed.json` share one parameterized canary, which reads each of the entry's samples as a file of the sample's type. The samples are test data, so they live in `CONSTRUCT_SAMPLES` in `tests/canary_skillspector.py`, keyed by the entry's name, with a pair for each file type a reader hands the construct on from, and a fast test fails on an entry with no samples there. For an `our parser` entry, SkillSpector gives up on both samples, and our parser reads the clean one as known harmless and finds the planted danger. A `SkillSpector` entry is a regression guard: SkillSpector reads its clean sample and flags its planted one. When a problem is fixed at the source, flip the entry's `handled_by`.

Canaries for the skills CLI are in `tests/test_canaries_skills_cli.py` and run with the other tests. SkillSpector's scans take seconds each, so its canaries are in `tests/canary_skillspector.py` and run with the vet check:

```bash
scripts/install-scanner.sh
python3 -m unittest discover -s tests -p 'canary_*.py'
```

When a dependency behavior test fails:

1. Confirm with one full run: a real install or scan at the new lock.
2. Change the dependency behavior test to assert what the adapter behavior test asserts, so it stays as a guard against the problem coming back.
3. Remove the adapter behavior test and the code path its message names.
