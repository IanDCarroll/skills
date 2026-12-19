# Adopting the skills in another repo

Any repo can install Matt Pocock's skills at project scope the way this repo does: from one vetted commit, through this repo's pinned `skills` CLI, for the `claude-code` and `universal` agents only. Installs are per project only; nothing goes into `~/.claude/skills` or `~/.agents/skills`.

## Install

1. In a clone of this repo, install the pinned CLI without running package scripts:

   ```bash
   npm ci --ignore-scripts --no-fund
   ```

2. From the root of the repo that adopts the skills, run that CLI once per ready bucket, at the commit this repo's `skills-lock.json` records:

   ```bash
   SKILLS=/path/to/this/repo/node_modules/.bin/skills
   COMMIT=<the 40-character commit from this repo's skills-lock.json>
   for bucket in engineering productivity; do
     DO_NOT_TRACK=1 "$SKILLS" add "mattpocock/skills/skills/$bucket#$COMMIT" --skill '*' --agent claude-code universal --yes
   done
   ```

   The path after the repo name selects a bucket, so only `engineering` and `productivity` install, never the in-progress, misc or deprecated ones. Naming the two agents keeps every write inside `.agents/skills` and `.claude/skills`; `--agent '*'` writes into dozens of other agents' folders, including a repo's own `skills/`.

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

Declare this repo's SessionStart check in the adopting repo's `.claude/settings.json`, so every session that starts or resumes keeps the installed skills matching the lock:

```json
{
  "hooks": {
    "SessionStart": [
      {
        "matcher": "startup|resume",
        "hooks": [
          { "type": "command", "command": "python3 /path/to/this/repo/hooks/check-installed-skills.py" }
        ]
      }
    ]
  }
}
```

At each session start it:

- restores skills the lock records but the repo lacks, as the restore above does, for a fresh worktree or cloud session;
- warns, naming each one, about skills that differ from the lock or that the lock does not record;
- warns about any personal skill in `~/.claude/skills`, since it would shadow the project skill of the same name.

Each warning says how to fix it. The check never blocks a session. It runs the CLI from this repo's clone, so the clone, with step 1's `npm ci` done, must be on the machine the session runs on.

## Vetting

Both `skill-vetting` stages must pass on a commit before any repo installs it. When the commit is the one this repo already locked, its `VETTED` record in `skills/engineering/skill-vetting/triage-records.json` (under `libraries`, by repo and commit) covers it: reuse it rather than vetting again. A different commit is vetted here first, then locked here, then adopted.

## Upgrading

Upgrade by running the install again at the new vetted commit. The change shows as a diff of `skills-lock.json`: the `commit` and each skill's `computedHash`.
