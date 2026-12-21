#!/usr/bin/env bash
set -uo pipefail

# Runs skill-vetting on each distinct source and commit in skills-lock.json:
# provenance with the ancestry check, then the scan, then the report of newer
# release tags. Each library is scanned in the folder its triage records name,
# or as the skill folders its .claude-plugin/plugin.json publishes when that is
# the folder they name.
# The libraries are vetted in parallel, each into its own log, and the logs are
# printed in lock order once each has finished.
# It runs every library before exiting 1 when any of them was not vetted.
# This repo's own skills, named by .claude-plugin/plugin.json's repository, are
# left out: CI's own-library-vet job vets them, as skill-vetting's Your own library
# section says.

root="$(cd "$(dirname "$0")/.." && pwd)"
skill="$root/skills/engineering/skill-vetting"
own="$(jq -r '.repository | sub("^https://github.com/"; "")' "$root/.claude-plugin/plugin.json")"
logs="$(mktemp -d)"
trap 'rm -rf "$logs"' EXIT

vet_library() {
  local source="$1" commit="$2" folder status=0
  echo "== $source $commit"
  folder="$(jq -r --arg repo "$source" '.libraries[] | select(.repo == $repo) | .folder // empty' "$skill/reviewed.json")"
  python3 "$skill/vetting.py" "$source" "$commit" ${folder:+--folder "$folder"} || status=1
  python3 "$skill/provenance.py" releases "$source" "$commit" || status=1
  return "$status"
}

pids=()
while read -r source commit; do
  if [ "$source" = "$own" ]; then
    echo "== $source $commit is this repo's own skills, vetted by CI's own-library-vet job"
    continue
  fi
  vet_library "$source" "$commit" > "$logs/${#pids[@]}.log" 2>&1 &
  pids+=("$!")
done < <(jq -r '.skills[] | "\(.source) \(.commit)"' "$root/skills-lock.json" | sort -u)

status=0
for number in "${!pids[@]}"; do
  wait "${pids[$number]}" || status=1
  cat "$logs/$number.log"
done

exit "$status"
