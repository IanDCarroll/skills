#!/usr/bin/env bash
set -euo pipefail

# Installs third-party skills at project scope for Claude Code and the
# universal .agents folder only, through the skills CLI pinned in
# package-lock.json. With a library and a commit, adds that library's ready
# skills at that commit and records them in skills-lock.json: for
# mattpocock/skills, each skill its .claude-plugin/plugin.json publishes at
# that commit. Without arguments, restores exactly what skills-lock.json
# records.

if [ $# -gt 0 ]; then
  case "$1" in
    mattpocock/skills) ;;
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
  if [ "$1" = mattpocock/skills ]; then
    published="$(curl -fsSL "https://raw.githubusercontent.com/$1/$2/.claude-plugin/plugin.json")" || {
      echo "install-skills: $1 has no .claude-plugin/plugin.json at $2, so there is no list of published skills to add" >&2
      exit 1
    }
    folders=()
    while IFS= read -r folder; do
      folders+=("$folder")
    done < <(python3 -c 'import json, sys; sys.stdout.writelines(path.removeprefix("./") + "\n" for path in json.load(sys.stdin)["skills"])' <<<"$published")
    if [ ${#folders[@]} -eq 0 ]; then
      echo "install-skills: $1's .claude-plugin/plugin.json at $2 publishes no skills" >&2
      exit 1
    fi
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
