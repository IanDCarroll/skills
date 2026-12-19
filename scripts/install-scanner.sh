#!/usr/bin/env bash
set -euo pipefail

# Installs SkillSpector into skill-vetting's own environment in this repo,
# exactly as requirements.txt locks it: SkillSpector from git at its vetted
# commit, never from PyPI, and every dependency at an exact version.

skill="$(cd "$(dirname "$0")/.." && pwd)/skills/engineering/skill-vetting"
uv venv --clear --managed-python --python 3.13 "$skill/.venv"
uv pip sync --strict --python "$skill/.venv/bin/python" "$skill/requirements.txt"
