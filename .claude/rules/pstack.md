# pstack in Claude Code

Claude Code only. The pstack section of `CLAUDE.md` says where `<pstack>` lives and maps the renamed skills, for any agent tool. This rule adds what Claude Code alone needs, since pstack ships a harness guide for Claude Code and no other tool:

- Before you run a pstack skill, read `.agents/pstack/docs/harness/claude-code.md` once per session and map each Cursor name with its tables.
- `pstack:poteto-agent` and `pstack:comment-sicko` are the project agents `poteto-agent` and `comment-sicko`. When you start `poteto-agent`, give it the absolute path of `.claude/skills/poteto-mode/SKILL.md`.
- `/pstack:<name>` is `/<name>`, after the name map in `CLAUDE.md`.
