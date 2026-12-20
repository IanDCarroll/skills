#!/usr/bin/env bash
set -euo pipefail

# Installs third-party skills at project scope for Claude Code and the
# universal .agents folder only, through the skills CLI pinned in
# package-lock.json. With a library and a commit, adds that library's ready
# skills at that commit and records them in skills-lock.json: for
# mattpocock/skills, each skill its .claude-plugin/plugin.json publishes at
# that commit. Without arguments, restores exactly what skills-lock.json
# records. A skill another source already installs under the same name is
# refused unless the library declares a rename for it. pstack's agents go into
# .claude/agents and its README, guide and Claude Code harness guide into
# .agents/pstack, at the commit the skills come from.

cd "$(dirname "$0")/.."

copy_pstack_extras() {
  local commit="$1" top="plugins-$1/pstack" extracted
  extracted="$(mktemp -d)"
  curl -fsSL "https://codeload.github.com/cursor/plugins/tar.gz/$commit" \
    | tar -xz -C "$extracted" --strip-components=2 "$top/agents" "$top/README.md" "$top/docs/guide" "$top/docs/harness/claude-code.md"
  mkdir -p .claude/agents .agents
  mv "$extracted"/agents/*.md .claude/agents/
  rmdir "$extracted/agents"
  rm -rf .agents/pstack
  mv "$extracted" .agents/pstack
}

if [ $# -gt 0 ]; then
  renames=()
  case "$1" in
    mattpocock/skills) ;;
    NVIDIA/SkillSpector) folders=(skills) ;;
    cursor/plugins) folders=(pstack) renames=(tdd:pstack-tdd teach:pstack-teach) ;;
    *)
      echo "install-skills: '$1' has no ready folders listed; this script installs mattpocock/skills, NVIDIA/SkillSpector and cursor/plugins" >&2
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

npm ci --ignore-scripts --no-fund
export DO_NOT_TRACK=1
if [ $# -gt 0 ]; then
  if [ "$1" = mattpocock/skills ]; then
    names="$(printf '%s\n' "${folders[@]##*/}")"
  else
    names="$(NO_COLOR=1 npx --no-install skills add "$1/${folders[0]}#$2" --list \
      | python3 -c 'import re, sys; sys.stdout.writelines(name + "\n" for name in re.findall(r"^│    (\S+)$", sys.stdin.read(), re.MULTILINE))')"
    if [ -z "$names" ]; then
      echo "install-skills: the skills CLI listed no skills in $1/${folders[0]} at $2" >&2
      exit 1
    fi
  fi
  python3 -c '
import json, pathlib, sys
library, *renames = sys.argv[1:]
renamed = dict(rename.split(":") for rename in renames)
lock = pathlib.Path("skills-lock.json")
installed = json.loads(lock.read_text())["skills"] if lock.exists() else {}
clashes = []
for name in sys.stdin.read().split():
    source = installed.get(renamed.get(name, name), {}).get("source", library)
    if source != library:
        clashes.append(name)
        print(f"install-skills: {library} publishes {name!r}, which {source} already installs under that name; declare a rename for it", file=sys.stderr)
sys.exit(1 if clashes else 0)
' "$1" "${renames[@]+"${renames[@]}"}" <<<"$names"
fi
if [ $# -eq 0 ]; then
  npx --no-install skills install --frozen-lockfile --agent claude-code universal
  pstack_commit="$(python3 -c 'import json, sys; sys.stdout.writelines({entry["commit"] + "\n" for entry in json.load(open("skills-lock.json"))["skills"].values() if entry["source"] == "cursor/plugins"})')"
  if [ -n "$pstack_commit" ]; then
    copy_pstack_extras "$pstack_commit"
  fi
elif [ ${#renames[@]} -eq 0 ]; then
  for folder in "${folders[@]}"; do
    npx --no-install skills add "$1/$folder#$2" --skill '*' --agent claude-code universal --yes
  done
else
  npx --no-install skills add "$1/${folders[0]}#$2" --skill '*' --exclude "${renames[@]%%:*}" --agent claude-code universal --yes
  for rename in "${renames[@]}"; do
    npx --no-install skills add "$1/${folders[0]}#$2" --skill "${rename%%:*}" --rename "${rename#*:}" --agent claude-code universal --yes
  done
fi
if [ "${1:-}" = cursor/plugins ]; then
  copy_pstack_extras "$2"
fi
