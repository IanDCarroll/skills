#!/usr/bin/env bash
set -euo pipefail

# Prints the shell line that puts skill-vetting's scanner environment first on
# the PATH, so `skillspector` runs from it. Use it with
# `eval "$(scripts/scanner-path.sh)"`.

bin="$(cd "$(dirname "$0")/.." && pwd)/skills/engineering/skill-vetting/.venv/bin"
echo "export PATH=\"$bin:\$PATH\""
