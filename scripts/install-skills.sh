#!/usr/bin/env bash
set -euo pipefail

# Installs Matt Pocock's skills at project scope for every agent, through the
# skills CLI pinned in package-lock.json. With a commit, adds the library at
# that commit and records it in skills-lock.json. Without one, restores
# exactly what skills-lock.json records.

if [ $# -gt 0 ] && [[ ! "$1" =~ ^[0-9a-f]{40}$ ]]; then
  echo "install-skills: '$1' is not a full commit; a tag or branch can move, so pass the 40-character commit" >&2
  exit 1
fi

cd "$(dirname "$0")/.."
npm ci --ignore-scripts --no-fund
export DO_NOT_TRACK=1
if [ $# -eq 0 ]; then
  npx --no-install skills install --frozen-lockfile --agent '*'
else
  npx --no-install skills add "mattpocock/skills@$1" --skill '*' --agent '*' --yes
fi
