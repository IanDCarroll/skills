# Adopting the skills in another repo

Any repo can install Matt Pocock's skills at project scope the way this repo does: from one vetted commit, through this repo's pinned `skills` CLI, for the `claude-code` and `universal` agents only. Installs are per project only; nothing goes into `~/.claude/skills` or `~/.agents/skills`.

## Install

1. In a clone of this repo, install the pinned CLI without running package scripts:

   ```bash
   npm ci --ignore-scripts --no-fund
   ```

2. From the root of the repo that adopts the skills, run that CLI once per skill that Matt Pocock's `.claude-plugin/plugin.json` publishes, at the commit this repo's `skills-lock.json` records:

   ```bash
   SKILLS=/path/to/this/repo/node_modules/.bin/skills
   COMMIT=<the 40-character commit from this repo's skills-lock.json>
   PUBLISHED=$(curl -fsSL "https://raw.githubusercontent.com/mattpocock/skills/$COMMIT/.claude-plugin/plugin.json" \
     | python3 -c 'import json, sys; sys.stdout.writelines(path.removeprefix("./") + "\n" for path in json.load(sys.stdin)["skills"])')
   for skill in $PUBLISHED; do
     DO_NOT_TRACK=1 "$SKILLS" add "mattpocock/skills/$skill#$COMMIT" --skill '*' --agent claude-code universal --yes
   done
   ```

   The path after the repo name selects one skill folder, and `plugin.json`'s `skills` array at that commit lists the skills he publishes, so exactly those install, never the in-progress, misc or deprecated ones. `scripts/install-skills.sh` reads the same list. Naming the two agents keeps every write inside `.agents/skills` and `.claude/skills`; `--agent '*'` writes into dozens of other agents' folders, including a repo's own `skills/`.

   SkillSpector's skills install the same way, from its one ready folder at the commit this repo's lock records for `NVIDIA/SkillSpector`:

   ```bash
   DO_NOT_TRACK=1 "$SKILLS" add "NVIDIA/SkillSpector/skills#$COMMIT" --skill '*' --agent claude-code universal --yes
   ```

3. Ignore both folders whole, and commit only the lock:

   ```bash
   printf '.agents/skills/\n.claude/skills/\n' >> .gitignore
   git add .gitignore skills-lock.json
   ```

   A committed `.claude/skills` would stop a worktree from falling back to the main checkout's project skills.

## Restore

A fresh clone, worktree or cloud session restores exactly what the lock records, naming the agents again so the CLI does not link to whatever it last selected:

```bash
DO_NOT_TRACK=1 "$SKILLS" install --frozen-lockfile --agent claude-code universal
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
- warns, naming each one, about skills that differ from the lock or that the lock does not record.

Each warning says how to fix it. The check never blocks a session. It runs the CLI from this repo's clone, so the clone, with step 1's `npm ci` done, must be on the machine the session runs on.

The second hook puts SkillSpector's scanner environment in this repo's clone on the session's `PATH`, so the installed `skill-inspector` skill finds `skillspector`. It appends one line to the file Claude Code names in `CLAUDE_ENV_FILE`, and does nothing when the clone has no scanner environment (build it with `scripts/install-scanner.sh`). Neither hook blocks a session. PowerShell hooks don't read that file. Other agents and terminals put the scanner on the `PATH` themselves:

```bash
eval "$(/path/to/this/repo/scripts/scanner-path.sh)"
```

## Vetting

Both `skill-vetting` stages must pass on a commit before any repo installs it. When the commit is the one this repo already locked, its `VETTED` record in `skills/engineering/skill-vetting/triage-records.json` (under `libraries`, by repo and commit) covers it: reuse it rather than vetting again. A different commit is vetted here first, then locked here, then adopted.

## Upgrading

Upgrade by running the install again at the new vetted commit. The change shows as a diff of `skills-lock.json`: the `commit` and each skill's `computedHash`.
