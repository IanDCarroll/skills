#!/usr/bin/env bash
set -uo pipefail

# Runs skill-vetting on each distinct source and commit in skills-lock.json:
# provenance with the ancestry check, then the scan, then the report of newer
# release tags. Each library is scanned in the folder its triage records name,
# or as the skill folders its .claude-plugin/plugin.json publishes when that is
# the folder they name.
# It runs every library before exiting 1 when any of them was not vetted.

root="$(cd "$(dirname "$0")/.." && pwd)"
skill="$root/skills/engineering/skill-vetting"
status=0

while read -r source commit; do
  echo "== $source $commit"
  folder="$(jq -r --arg repo "$source" '.libraries[] | select(.repo == $repo) | .folder // empty' "$skill/triage-records.json")"
  python3 "$skill/vetting.py" "$source" "$commit" ${folder:+--folder "$folder"} || status=1
  python3 "$skill/provenance.py" releases "$source" "$commit" || status=1
done < <(jq -r '.skills[] | "\(.source) \(.commit)"' "$root/skills-lock.json" | sort -u)

exit "$status"
