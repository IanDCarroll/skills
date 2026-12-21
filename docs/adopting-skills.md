# Adopting the skills in another repo

Any repo can install Matt Pocock's skills and this repo's own at project scope the way this repo does: from one vetted commit, through this repo's pinned `skills` CLI, for the `claude-code` and `universal` agents only. Installs are per project only; nothing goes into `~/.claude/skills` or `~/.agents/skills`.

## Install

1. From a clone of this repo, run its install script once per library, naming the adopting repo with `--project`. A third-party library installs at the commit this repo's `skills-lock.json` records for it; this repo's own skills install at a commit of its default branch, vetted as the Vetting section below says:

   ```bash
   python3 /path/to/this/repo/scripts/install_skills.py mattpocock/skills COMMIT --project /path/to/the/adopting/repo
   python3 /path/to/this/repo/scripts/install_skills.py NVIDIA/SkillSpector COMMIT --project /path/to/the/adopting/repo
   python3 /path/to/this/repo/scripts/install_skills.py IanDCarroll/skills COMMIT --project /path/to/the/adopting/repo
   ```

   The script installs the pinned CLI in this repo's clone with `npm ci --ignore-scripts --no-fund`, then runs it in the adopting repo for the `claude-code` and `universal` agents only. For Matt Pocock's library and this repo's own it fetches `.claude-plugin/plugin.json` at that commit and adds each skill folder its `skills` array publishes, so exactly those install, never the in-progress, misc or deprecated ones. It refuses a listed folder that is not under `skills/` in lowercase letters, digits and hyphens, so a path that climbs out or names another commit never reaches the CLI. For SkillSpector it adds its one ready folder, `skills`. Naming the two agents keeps every write inside `.agents/skills` and `.claude/skills`; `--agent '*'` writes into dozens of other agents' folders, including a repo's own `skills/`.

   Every program the script starts gets only the variables `skills/engineering/skill-vetting/short_environment.py` names, with telemetry off, so no token in your shell reaches the CLI.

2. Ignore both folders whole, and commit only the lock:

   ```bash
   printf '.agents/skills/\n.claude/skills/\n' >> .gitignore
   git add .gitignore skills-lock.json
   ```

   A committed `.claude/skills` would stop a worktree from falling back to the main checkout's project skills.

## pstack

pstack is the `pstack` folder of `cursor/plugins`, written for Cursor. It installs at the commit this repo's lock records for `cursor/plugins`, with three additions the `skills` CLI does not make. The install script makes the first two:

```bash
python3 /path/to/this/repo/scripts/install_skills.py cursor/plugins COMMIT --project /path/to/the/adopting/repo
```

1. **Skills, two renamed.** The CLI overwrites a skill when a second source installs the same name, and pstack's `tdd` and `teach` share their names with Matt Pocock's. Matt Pocock's keep their names, since his other skills call `tdd`, and pstack's install as `pstack-tdd` and `pstack-teach`. The lock records each renamed skill's original name, so a restore keeps the new names. The install script refuses a library that publishes a name another source already installs, unless the script declares a rename for it. It reads the names from the skill list the CLI resolves at that commit, `skills add <source>#<commit> --list`, before it installs anything.

2. **Agents and docs.** The CLI installs no agents. The install script runs this repo's `scripts/copy-pstack-glue.sh` in the adopting repo at the same commit. It fetches each file pstack's glue needs by its exact path at that commit, no tarball and no clone: its two agents into `.claude/agents/`, and `README.md`, the pages of `docs/guide/` and `docs/harness/claude-code.md` into `.agents/pstack/`. The list of files is in that script; an upgrade that adds or drops one updates it. Ignore them:

   ```bash
   printf '.agents/pstack/\n.claude/agents/comment-sicko.md\n.claude/agents/poteto-agent.md\n' >> .gitignore
   ```

   With `--missing`, the glue script fetches only the files the repo lacks. A restore and the session hook below run it that way, at the commit the lock records.

3. **The project instructions.** Copy the pstack section of this repo's `CLAUDE.md` into the adopting repo's `CLAUDE.md` or `AGENTS.md`, so any agent tool reads it. It says that `<pstack>` is `.agents/pstack` and maps `tdd` and `teach` to their new names. For Claude Code, also copy `.claude/rules/pstack.md` into the adopting repo's `.claude/rules/` and commit it. It tells Claude Code to read pstack's Claude Code harness guide before running a pstack skill and maps pstack's agent and command names. It is Claude Code only, since pstack ships a harness guide for Claude Code alone.

### The poteto-agent model

`poteto-agent` sets a Cursor model name in its `model:` line, `claude-opus-5-5-xhigh-fast`, which is not a Claude Code model. Tested with Claude Code 2.1.309: starting the agent without a model still runs it, on a fallback model the session did not choose (Opus 5 in the test, with a session on Haiku), and the result opens with "This agent switched to Opus 5 because its earlier model could not be used." So pass `model` and `effort` on every call that starts it, as pstack's harness guide says.

### The models rule

`setup-pstack` writes `~/.claude/rules/pstack-models.md`, which sets the model and effort for each pstack role. Models depend on the machine, so it is personal configuration: each user runs `setup-pstack` once, and no repo commits it. When uninstalling pstack, remove it or keep it for another repo that still uses pstack.

## Restore

A fresh clone, worktree or cloud session restores exactly what the lock records, naming the agents again so the CLI does not link to whatever it last selected, and with pstack in the lock, its missing agents and docs at the commit the lock records:

```bash
python3 /path/to/this/repo/scripts/install_skills.py --project /path/to/the/adopting/repo
```

## Session start

Declare this repo's SessionStart hooks in the adopting repo's `.claude/settings.json`, so every session that starts or resumes keeps the installed skills matching the lock:

```json
{
  "hooks": {
    "SessionStart": [
      {
        "matcher": "startup|resume",
        "hooks": [
          { "type": "command", "command": "python3 /path/to/this/repo/hooks/check-installed-skills.py" },
          { "type": "command", "command": "bash /path/to/this/repo/hooks/put-scanner-on-path.sh" }
        ]
      }
    ]
  }
}
```

At each session start it:

- restores skills the lock records but the repo lacks, as the restore above does, for a fresh worktree or cloud session;
- restores pstack's agents and docs the repo lacks, at the commit the lock records for `cursor/plugins`;
- warns, naming each one, about skills that differ from the lock or that the lock does not record;
- warns, naming each one, about an installed skill's reference to another library's skill that has no reviewed verdict in the repo's `cross-library-references.json`.

Each warning says how to fix it. The check never blocks a session. It runs the CLI from this repo's clone, so the clone, with the install script run once, must be on the machine the session runs on.

The second hook puts SkillSpector's scanner environment in this repo's clone on the session's `PATH`, so the installed `skill-inspector` skill finds `skillspector`. It appends one line to the file Claude Code names in `CLAUDE_ENV_FILE`, and when the clone has no scanner environment it appends nothing and says so on stderr (build it with `scripts/install-scanner.sh`). Neither hook blocks a session. PowerShell hooks don't read that file. Other agents and terminals put the scanner on the `PATH` themselves:

```bash
bin="$(/path/to/this/repo/scripts/scanner-path.sh)" && export PATH="$bin:$PATH"
```

## Vetting

Both `skill-vetting` stages must pass on a commit before any repo installs it. When the commit is the one this repo already locked, its `VETTED` record in `skills/engineering/skill-vetting/reviewed.json` (under `libraries`, by repo and commit) covers it: reuse it rather than vetting again. A different commit is vetted here first, then locked here, then adopted. This repo's own skills are vetted at the chosen commit as `skill-vetting`'s Your own library section says.

## Upgrading

Upgrade by running the install again at the new vetted commit. The change shows as a diff of `skills-lock.json`: the `commit` and each skill's `computedHash`.
