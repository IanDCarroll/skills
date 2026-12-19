#!/usr/bin/env bash
set -euo pipefail

# Installs Matt Pocock's skills at project scope for Claude Code and the
# universal .agents folder only, through the skills CLI pinned in
# package-lock.json. With a commit, adds the library's ready buckets,
# engineering and productivity, at that commit and records them in
# skills-lock.json. Without one, restores exactly what skills-lock.json records.

if [ $# -gt 0 ] && [[ ! "$1" =~ ^[0-9a-f]{40}$ ]]; then
  echo "install-skills: '$1' is not a full commit; a tag or branch can move, so pass the 40-character commit" >&2
  exit 1
fi

cd "$(dirname "$0")/.."
npm ci --ignore-scripts --no-fund
export DO_NOT_TRACK=1
if [ $# -eq 0 ]; then
  npx --no-install skills install --frozen-lockfile --agent claude-code universal
else
  for bucket in engineering productivity; do
    npx --no-install skills add "mattpocock/skills/skills/$bucket#$1" --skill '*' --agent claude-code universal --yes
  done
fi
