#!/usr/bin/env bash
set -euo pipefail

# Copies the pstack files its glue needs, at one commit of cursor/plugins, into
# the project in the working directory: its agents into .claude/agents, and its
# README, guide and Claude Code harness guide into .agents/pstack. Each file is
# fetched by its exact path at that commit.

commit="$1"
agents=(comment-sicko.md poteto-agent.md)
docs=(
  README.md
  docs/harness/claude-code.md
  docs/guide/README.md
  docs/guide/01-setup.md
  docs/guide/02-poteto-mode.md
  docs/guide/03-understand.md
  docs/guide/04-design.md
  docs/guide/05-build-and-clean.md
  docs/guide/06-verify-and-ship.md
  docs/guide/07-overnight.md
  docs/guide/08-principles.md
  docs/guide/09-make-it-yours.md
  docs/guide/10-recipes-and-pitfalls.md
)

fetch() {
  curl -fsSL --create-dirs -o "$2" "https://raw.githubusercontent.com/cursor/plugins/$commit/pstack/$1"
}

rm -rf .agents/pstack
for agent in "${agents[@]}"; do
  fetch "agents/$agent" ".claude/agents/$agent"
done
for doc in "${docs[@]}"; do
  fetch "$doc" ".agents/pstack/$doc"
done
