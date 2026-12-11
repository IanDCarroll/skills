#!/usr/bin/env bash
# Installs one skill's pinned tools from its package-lock.json into a folder of
# the user's, never into the repo being worked on, and prints the bin folder.
# Usage: install.sh SKILL_FOLDER
set -euo pipefail

skill="${1:?usage: install.sh SKILL_FOLDER}"
skill="$(cd "$skill" && pwd)"
if [[ ! -f "$skill/package-lock.json" ]]; then
  echo "$skill has no package-lock.json, so it has no tools to install" >&2
  exit 1
fi

target="${IANDCARROLL_SKILLS_TOOLS:-$HOME/.cache/iandcarroll-skills/tools}/$(basename "$skill")"
mkdir -p "$target"
rm -f "$target/installed-lock.json"
cp "$skill/package.json" "$skill/package-lock.json" "$target/"
(cd "$target" && npm ci --ignore-scripts --no-audit --no-fund --engine-strict --registry=https://registry.npmjs.org >&2)
cp "$skill/package-lock.json" "$target/installed-lock.json"
echo "$target/node_modules/.bin"
