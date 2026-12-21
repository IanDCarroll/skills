Skills are organized into bucket folders under `skills/`:

- `discovery/`: turning a raw capture of a source into a puller and a spec
- `engineering/`: day-to-day code work, useful in any repo
- `media/`: editing recorded media: footage, sound and the timelines that join them
- `tools/`: small deterministic tools that other skills and people call

Each bucket folder has a `README.md` that lists every skill in it with a one-line description, the skill name linked to its `SKILL.md`. The top-level `README.md` links each bucket.

Every `SKILL.md` starts with front matter holding `name` (the folder's name), a one-line `description` and `metadata.status`: `stub`, `draft` or `ready`. `scripts/check_skills.py` checks this, and CI runs it.

`.claude-plugin/` is a stub: the plugin is not published. Keep `plugin.json`'s `skills` array in step with the skills that are `draft` or `ready`.

Skills libraries, this repo's own among them, install through the `skills` CLI, pinned to an exact version in the root `package.json` and `package-lock.json` and run by `scripts/install_skills.py`, tested in `tests/test_install_skills.py`. It installs into the project `--project` names, this repo by default, runs every child with list arguments and the short environment in `skills/engineering/skill-vetting/short_environment.py`, and refuses a folder from `plugin.json` that is not `skills/` plus lowercase, digit and hyphen segments. When an install or restore is done it prints the command that runs `scripts/cross_library_references.py`, which fails on an installed skill's reference to another library's skill until its verdict is recorded, as `CONTRIBUTING.md` says. The script refuses a library that publishes a skill name another source already installs unless it declares a rename, since the CLI would overwrite the first; pstack's `tdd` and `teach` install as `pstack-tdd` and `pstack-teach`. Adding this repo also adds every other library this repo's `skills-lock.json` records at that commit, each at its locked commit, through the same add, so one command installs the bundle; the lock's entries for this repo itself are skipped. For SkillSpector and pstack it reads the skill names from `skills add <source>#<commit> --list`, the list the CLI resolves at that commit. `scripts/copy-pstack-glue.sh` copies pstack's agents into `.claude/agents/` and its docs into `.agents/pstack/`, both gitignored, fetching each file by its exact path at the locked commit; the pstack section below maps pstack's folder and renamed skills for any agent tool, and the committed `.claude/rules/pstack.md` adds what only Claude Code needs. SkillSpector's scanner, which `skill-vetting` runs, installs per project too: `scripts/install-scanner.sh` builds that skill's own gitignored `.venv` from its `requirements.txt`, with SkillSpector from git at its vetted commit, never from PyPI. The committed `skills-lock.json` is the one record of each library's commit. Dependabot watches the CLI's version; a bump merges only after the CLI passes the `skill-vetting` provenance and dependency checks again. CI's `skills-lock` job restores the skills from the lock, runs the reference check as its own step, and runs `skills check --project` whatever the reference check's result. The lock check fails, naming the skill, when a skill at its locked commit no longer matches the lock's hash, an installed copy has local changes, or a source can't be checked. CI's advisory `vet-locked-libraries` workflow runs `scripts/vet-locked-libraries.sh`, tested in `tests/test_vet_locked_libraries.py`, whenever the lock or `skill-vetting` changes, and weekly so a new upstream release is noticed without a lock change: for each distinct source and commit in the lock, `skill-vetting`'s provenance and scan, in the folder its triage records name, then its newer release tags. It skips this repo's own source, named by `.claude-plugin/plugin.json`'s `repository`, which CI's `own-library-vet` job vets instead. It reports and never fails the pipeline. CI's `workflows` job lints the workflow files with actionlint, installed at a pinned version.

The plugin's hooks are declared in `hooks/hooks.json`. `hooks/guard-git.py` blocks git commands that break git-workflow's mechanical rules: each rule is one function in its `RULES` list, tested in `tests/test_guard_git.py`.

This repo's own SessionStart hooks are declared in `.claude/settings.json`, and neither blocks a session. In another repo the install script declares the same two hooks, by this clone's path, in that repo's `.claude/settings.local.json`. `hooks/check-installed-skills.py` restores missing project skills, and pstack's missing agents and docs, from `skills-lock.json` and warns, with a fix, when installed skills differ from the lock or reach another library's skill without a reviewed verdict. It runs the skills CLI with the short environment, as the install script does, and is tested in `tests/test_check_installed_skills.py`. `hooks/put-scanner-on-path.sh` appends to `$CLAUDE_ENV_FILE` a line, quoted with `printf %q`, that puts the folder `scripts/scanner-path.sh` prints first on the `PATH`, putting `skill-vetting`'s scanner environment on the session's `PATH` so the installed `skill-inspector` skill finds `skillspector`. Both are tested in `tests/test_install_skills.py`.

## Where skills are installed

- **Per project only, for every library**: third-party libraries and this repo's own skills install at project scope into the repo that uses them, from this repo, through the pinned `skills` CLI. This repo is one of them: its committed `skills-lock.json` locks its own published skills at a vetted commit of its default branch. No personal plugins and no personal skill folders: a personal copy in `~/.claude/skills` outranks a project copy of the same name and would silently shadow the locked one.
- **The self-lock is the release**: the commit this repo's `skills-lock.json` records for `IanDCarroll/skills` is the release. Adopters install the bundle at that commit, with the libraries that commit's lock records, and reuse the `VETTED` records in that commit's `skills/engineering/skill-vetting/reviewed.json`, not the default branch tip's. That commit is the record of what an adopting repo has installed, so nothing about the skills is committed there. A third-party bump or skill change lands on the default branch unreleased; once it is judged fine, possibly right away, a new commit is locked as the release.
- **Two agents only**: a project install targets `claude-code` and `universal`, so it writes only `.claude/skills` and `.agents/skills`. Here both folders are gitignored whole and `skills-lock.json` is committed, since it is the release. In another repo the install keeps what it writes out of git through that checkout's `info/exclude`, and declares the SessionStart hooks in that repo's `.claude/settings.local.json`, as `docs/adopting-skills.md` says.
- **Published skills only**: install only the skills a library publishes as ready, not in-progress, misc or deprecated ones. For Matt Pocock's and this repo's own, that is the `skills` array of `.claude-plugin/plugin.json` at the installed commit, which `scripts/install_skills.py` reads; for SkillSpector, its `skills` folder; for pstack, every skill in the `pstack` folder of `cursor/plugins`.
- **Personal context is held separately**: memories, personal instructions and anything that names a person, their clients or their business stay out of every skill library, so the libraries stay generic.
- **The direction we follow**: project scope for anything a repo depends on, a committed lock file, pinned commits, and updates reviewed as a lock diff after vetting. This follows current community guidance, which is a direction, not a settled standard.

## Generic by design

Skills, tools and docs here are used across clients, so they never name a client, its people, hosts, repos, tickets or data. Name a source by its role (issue tracker, CI/build server, code host, deploy tool, chat, wiki), never by product: not "Jira", "Jenkins" or "GitHub Actions". This repo's own tracking may name GitHub, because that is where this repo lives. The open-source dev-waymark repo may be named.

A local, gitignored `.deny-list` holds the client terms to keep out. The pre-commit and commit-msg hooks in `.githooks/` refuse a change that adds one. Run `git config core.hooksPath .githooks` once per clone.

## Tools a skill uses

A skill that uses an outside tool follows detect, ask, fall back:

1. **Detect**: use the tool if it is already installed.
2. **Ask**: if it is missing, ask once before fetching it, saying what each tool is for and linking its source. Skip the question when the user has already opted in.
3. **Fall back**: if the answer is no, or the fetch fails, run the skill's manual procedure and say only "Tools not used to analyze; proceeding with manual alone."

A skill's tools are pinned in a `package.json` and `package-lock.json` in its own folder, and installed with `npm ci` from the public npm registry into a user-level folder, never into the repo being worked on.

The lock is our own and exact, even where upstream declares version ranges. When an advisory lands against a pinned tool, refresh the lock within the ranges upstream declares. Where a skill parses a tool's machine output (JSON, exit codes), the refresh includes a quick check that the output's shape has not changed.

## Prose

No em-dashes in this repo's prose. Rewrite the sentence with a comma, colon, period or parentheses instead.

## pstack

pstack's skills are written for Cursor and name its plugin's paths and skills. Read these project paths and names in their place:

- `<pstack>` is `.agents/pstack`. It holds pstack's `README.md`, `docs/guide/` and `docs/harness/claude-code.md`, at the commit `skills-lock.json` records for `cursor/plugins`.
- `<pstack>/skills/<name>/SKILL.md` is the installed skill, after the name map below: `.agents/skills/<name>/SKILL.md`, or `.claude/skills/<name>/SKILL.md` in Claude Code.

Two pstack skills install under new names, because another library already installs a skill with the same name. A pstack skill that names the old name means the new one:

| pstack's name | Installed as |
| --- | --- |
| `tdd` | `pstack-tdd` |
| `teach` | `pstack-teach` |

Claude Code only: `.claude/rules/pstack.md` says how to read pstack's harness guide for Claude Code and its agent names.

## Agent skills

### Issue tracker

Issues live in this repo's GitHub Issues. Commit subjects are plain, imperative and one line, with `(#n)` when the commit belongs to an issue. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels, unchanged. See `docs/agents/triage-labels.md`.

### Domain docs

Multi-context: a `GLOSSARY.md` per bucket under `skills/`, shared terms in the root `GLOSSARY.md`, all listed in `GLOSSARY-MAP.md`, and decisions in `docs/agents/decisions/`. See `docs/agents/domain.md`.
