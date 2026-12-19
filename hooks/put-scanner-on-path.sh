#!/usr/bin/env bash

# A Claude Code SessionStart hook. Appends scripts/scanner-path.sh's line to
# the file named by CLAUDE_ENV_FILE, which Claude Code runs before each Bash
# command, so the installed skill-inspector skill finds `skillspector`.
# Without that file there is nothing to append to, so it does nothing.

if [ -n "${CLAUDE_ENV_FILE:-}" ]; then
  "$(dirname "$0")/../scripts/scanner-path.sh" >> "$CLAUDE_ENV_FILE"
fi
