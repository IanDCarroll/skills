# pstack

pstack's skills are written for Cursor. Before you run a pstack skill, read `.agents/pstack/docs/harness/claude-code.md` once per session and map each Cursor name with its tables, reading these project paths and names in place of the plugin's:

- `<pstack>` is `.agents/pstack`. It holds pstack's `README.md`, `docs/guide/` and `docs/harness/claude-code.md`, at the commit `skills-lock.json` records for `cursor/plugins`.
- `<pstack>/skills/<name>/SKILL.md` is `.claude/skills/<name>/SKILL.md`, after the name map below.
- `pstack:poteto-agent` and `pstack:comment-sicko` are the project agents `poteto-agent` and `comment-sicko`. When you start `poteto-agent`, give it the absolute path of `.claude/skills/poteto-mode/SKILL.md`.
- `/pstack:<name>` is `/<name>`, after the name map below.

## Name map

Two pstack skills install under new names, because another library already installs a skill with the same name. A pstack skill that names the old name means the new one:

| pstack's name | Installed as |
| --- | --- |
| `tdd` | `pstack-tdd` |
| `teach` | `pstack-teach` |
