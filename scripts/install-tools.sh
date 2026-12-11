#!/usr/bin/env bash
# Installs the pinned tools of every skill that has them, as an opt-in made
# ahead of time. Skills then find them without asking.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
find "$root/skills" -name package-lock.json -not -path '*/node_modules/*' | sort | while read -r lock; do
  skill="$(dirname "$lock")"
  echo "Installing tools for $(basename "$skill")"
  bash "$root/skills/tools/optional-tools/install.sh" "$skill" >/dev/null
done
