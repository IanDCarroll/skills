# Adopting the skills in another repo

Any repo can install this repo's skills, with Matt Pocock's skills, pstack and SkillSpector's skills, at project scope the way this repo does: from one vetted commit, through this repo's pinned `skills` CLI, for the `claude-code` and `universal` agents only. Installs are per project only; nothing goes into `~/.claude/skills` or `~/.agents/skills`. The skills come to the job as a tool set: nothing about them is committed to the adopting repo, and the release commit is the record of what it has installed.

## Install

From a clone of this repo, run its install script once, at the release commit (the one this repo's `skills-lock.json` records for `IanDCarroll/skills`, as this repo's `CLAUDE.md` says under "Where skills are installed"), naming the adopting repo with `--project`:

```bash
python3 /path/to/this/repo/scripts/install_skills.py IanDCarroll/skills COMMIT --project /path/to/the/adopting/repo
```

It installs this repo's skills at that commit and every other library this repo's `skills-lock.json` records at that commit, each at the commit that lock records for it, and the adopting repo's local `skills-lock.json` records them all. The script installs the pinned CLI in this repo's clone with `npm ci --ignore-scripts --no-fund`, then runs it in the adopting repo for the `claude-code` and `universal` agents only. For Matt Pocock's library and this repo's own it fetches `.claude-plugin/plugin.json` at that commit and adds each skill folder its `skills` array publishes, so exactly those install, never the in-progress, misc or deprecated ones. It refuses a listed folder that is not under `skills/` in lowercase letters, digits and hyphens, so a path that climbs out or names another commit never reaches the CLI. For SkillSpector it adds its one ready folder, `skills`. Naming the two agents keeps every write inside `.agents/skills` and `.claude/skills`; `--agent '*'` writes into dozens of other agents' folders, including a repo's own `skills/`.

Every program the script starts gets only the variables `skills/engineering/skill-vetting/short_environment.py` names, with telemetry off, so no token in your shell reaches the CLI.

The script keeps what it installs out of git by appending the lines the checkout lacks to the adopting repo's `info/exclude`, which git reads and never commits, at the path git gives, so a worktree or submodule works too. The lines are `EXCLUDED` in `scripts/install_skills.py` and what `scripts/copy-pstack-glue.sh --paths` prints. It never touches the repo's `.gitignore` and commits nothing there. It also declares the session start hooks below in the adopting repo's `.claude/settings.local.json`.

## Where the install is

- **Restoring** is the same one command at the release commit. A fresh clone or cloud session has no skills until it runs there.
- **Worktrees** fall back to the main checkout's project skills, since nothing in `.claude/skills` is committed.

## pstack

pstack is the `pstack` folder of `cursor/plugins`, written for Cursor. It installs with this repo's skills, at the commit this repo's lock records for `cursor/plugins`, with three additions the `skills` CLI does not make. The install script makes the first two.

1. **Skills, two renamed.** The CLI overwrites a skill when a second source installs the same name, and pstack's `tdd` and `teach` share their names with Matt Pocock's. Matt Pocock's keep their names, since his other skills call `tdd`, and pstack's install as `pstack-tdd` and `pstack-teach`. The lock records each renamed skill's original name, so a restore keeps the new names. The install script refuses a library that publishes a name another source already installs, unless the script declares a rename for it. It reads the names from the skill list the CLI resolves at that commit, `skills add <source>#<commit> --list`, before it installs anything.

2. **Agents and docs.** The CLI installs no agents. The install script runs this repo's `scripts/copy-pstack-glue.sh` in the adopting repo at the same commit. It fetches each file pstack's glue needs by its exact path at that commit, no tarball and no clone: its two agents into `.claude/agents/`, and `README.md`, the pages of `docs/guide/` and `docs/harness/claude-code.md` into `.agents/pstack/`. The list of files is in that script, and only there: an upgrade that adds or drops one updates it, and the install's exclude lines follow, since the script's `--paths` mode prints what it writes. With `--missing`, the glue script fetches only the files the repo lacks. The session hook below runs it that way, at the commit the lock records.

3. **The project instructions.** Copy the pstack section of this repo's `CLAUDE.md` into the adopting repo's `CLAUDE.md` or `AGENTS.md`, so any agent tool reads it. It says that `<pstack>` is `.agents/pstack` and maps `tdd` and `teach` to their new names. For Claude Code, also copy `.claude/rules/pstack.md` into the adopting repo's `.claude/rules/`. It tells Claude Code to read pstack's Claude Code harness guide before running a pstack skill and maps pstack's agent and command names. It is Claude Code only, since pstack ships a harness guide for Claude Code alone. These are the repo's usual agent files, so whether to commit them is the adopting repo's call.

### The poteto-agent model

`poteto-agent` sets a Cursor model name in its `model:` line, `claude-opus-5-5-xhigh-fast`, which is not a Claude Code model. Tested with Claude Code 2.1.309: starting the agent without a model still runs it, on a fallback model the session did not choose (Opus 5 in the test, with a session on Haiku), and the result opens with "This agent switched to Opus 5 because its earlier model could not be used." So pass `model` and `effort` on every call that starts it, as pstack's harness guide says.

### The models rule

`setup-pstack` writes `~/.claude/rules/pstack-models.md`, which sets the model and effort for each pstack role. Models depend on the machine, so it is personal configuration: each user runs `setup-pstack` once, and no repo commits it. When uninstalling pstack, remove it or keep it for another repo that still uses pstack.

## Session start

The install script declares this repo's SessionStart hooks in the adopting repo's `.claude/settings.local.json`, so every session that starts or resumes keeps the installed skills matching the local lock. There is nothing to paste. The hook commands name the clone's path on this machine, and that file stays on this machine: the script adds `/.claude/settings.local.json` to the exclude, since Claude Code keeps the file out of git by itself only when Claude Code writes it first. The script keeps everything already in the file and adds its hooks only when the same entry is not there, so running the install again adds nothing.

At each session start it:

- restores skills the local lock records but the checkout lacks;
- restores pstack's agents and docs the repo lacks, at the commit the lock records for `cursor/plugins`;
- warns, naming each one, about skills that differ from the lock or that the lock does not record;
- warns, naming each one, about an installed skill's reference to another library's skill that has no reviewed verdict, either in this repo's `cross-library-references.json` at the release commit or in the adopting repo's own, if it has one.

Each warning says how to fix it. The check never blocks a session. It runs the CLI from this repo's clone, so the clone, with the install script run once, must be on the machine the session runs on.

The second hook puts SkillSpector's scanner environment in this repo's clone on the session's `PATH`, so the installed `skill-inspector` skill finds `skillspector`. It appends one line to the file Claude Code names in `CLAUDE_ENV_FILE`, and when the clone has no scanner environment it appends nothing and says so on stderr (build it with `scripts/install-scanner.sh`). Neither hook blocks a session. PowerShell hooks don't read that file. Other agents and terminals put the scanner on the `PATH` themselves:

```bash
bin="$(/path/to/this/repo/scripts/scanner-path.sh)" && export PATH="$bin:$PATH"
```

## Vetting

Both `skill-vetting` stages must pass on a commit before any repo installs it. For each library the release commit's lock records, its `VETTED` record in `skills/engineering/skill-vetting/reviewed.json` (under `libraries`, by repo and commit), read at the release commit, covers it: reuse it rather than vetting again. This repo's own skills have no such record: they are vetted as `skill-vetting`'s Your own library section says before this repo locks them, so the release commit is a vetted one.

## Upgrading

Upgrade by running the install again at the new release commit.
