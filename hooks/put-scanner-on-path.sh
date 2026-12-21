#!/usr/bin/env bash

# A Claude Code SessionStart hook. Appends a line that puts the folder
# scripts/scanner-path.sh prints first on the PATH to the file named by
# CLAUDE_ENV_FILE, which Claude Code runs before each Bash command, so the
# installed skill-inspector skill finds `skillspector`. The folder is quoted
# with printf %q, so the line reads it as written. Without that file there is
# nothing to append to, so it does nothing. It always exits 0, so it never
# blocks a session; a failure still shows on stderr.

if [ -n "${CLAUDE_ENV_FILE:-}" ] && bin="$("$(dirname "$0")/../scripts/scanner-path.sh")"; then
  printf 'export PATH=%q:"$PATH"\n' "$bin" >> "$CLAUDE_ENV_FILE"
fi
exit 0
