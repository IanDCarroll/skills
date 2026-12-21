#!/usr/bin/env bash
set -euo pipefail

# Prints the folder of skill-vetting's scanner environment that holds
# `skillspector`, or fails when that environment isn't built. Put it first on
# the PATH with `bin="$(scripts/scanner-path.sh)" && export PATH="$bin:$PATH"`.

bin="$(cd "$(dirname "$0")/.." && pwd)/skills/engineering/skill-vetting/.venv/bin"
if [ ! -d "$bin" ]; then
  echo "No scanner environment at $bin; build it with scripts/install-scanner.sh." >&2
  exit 1
fi
echo "$bin"
