#!/usr/bin/env bash
# Prints the bin folder of a skill's tools if they were installed from the
# skill's current package-lock.json; exits 1 otherwise.
# Usage: detect.sh SKILL_FOLDER
set -euo pipefail

skill="${1:?usage: detect.sh SKILL_FOLDER}"
skill="$(cd "$skill" && pwd)"
target="${IANDCARROLL_SKILLS_TOOLS:-$HOME/.cache/iandcarroll-skills/tools}/$(basename "$skill")"
cmp -s "$skill/package-lock.json" "$target/installed-lock.json" || exit 1
echo "$target/node_modules/.bin"
