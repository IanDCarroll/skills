#!/usr/bin/env bash
set -euo pipefail

# Installs third-party skills at project scope for Claude Code and the
# universal .agents folder only, through the skills CLI pinned in
# package-lock.json. With a library and a commit, adds that library's ready
# folders at that commit and records them in skills-lock.json. Without
# arguments, restores exactly what skills-lock.json records.

if [ $# -gt 0 ]; then
  case "$1" in
    mattpocock/skills) folders=(skills/engineering skills/productivity) ;;
    NVIDIA/SkillSpector) folders=(skills) ;;
    *)
      echo "install-skills: '$1' has no ready folders listed; this script installs mattpocock/skills and NVIDIA/SkillSpector" >&2
      exit 1
      ;;
  esac
  if [[ ! "${2:-}" =~ ^[0-9a-f]{40}$ ]]; then
    echo "install-skills: '${2:-}' is not a full commit; a tag or branch can move, so pass the 40-character commit" >&2
    exit 1
  fi
fi

cd "$(dirname "$0")/.."
npm ci --ignore-scripts --no-fund
export DO_NOT_TRACK=1
if [ $# -eq 0 ]; then
  npx --no-install skills install --frozen-lockfile --agent claude-code universal
else
  for folder in "${folders[@]}"; do
    npx --no-install skills add "$1/$folder#$2" --skill '*' --agent claude-code universal --yes
  done
fi
