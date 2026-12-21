#!/usr/bin/env bash
set -euo pipefail

# Copies the pstack files its glue needs, at one commit of cursor/plugins, into
# the project in the working directory: its agents into .claude/agents, and its
# README, guide and Claude Code harness guide into .agents/pstack. Each file is
# fetched by its exact path at that commit, overwriting the copy in place. With
# --missing, fetches only the files the project lacks and keeps the rest. A file
# dropped from these lists goes on the retired list, which removes it by name.

missing_only=false
if [ "$1" = --missing ]; then
  missing_only=true
  shift
fi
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
retired=()

fetch() {
  if [ "$missing_only" = true ] && [ -e "$2" ]; then
    return
  fi
  curl -fsSL --create-dirs -o "$2" "https://raw.githubusercontent.com/cursor/plugins/$commit/pstack/$1"
}

for doc in ${retired[@]+"${retired[@]}"}; do
  rm -f ".agents/pstack/$doc"
done
for agent in "${agents[@]}"; do
  fetch "agents/$agent" ".claude/agents/$agent"
done
for doc in "${docs[@]}"; do
  fetch "$doc" ".agents/pstack/$doc"
done
