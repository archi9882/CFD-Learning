#!/usr/bin/env bash
# Reproduce every number and figure in this project's README.
# Run from any folder. Activate your Python environment first. Time: under 1 minute.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p results figures

# Gate 1: automatic tests (mass conservation, lake at rest, mutation check).
python -m pytest -q test_core.py

# Gates 1 and 2a: numbers, figures and results/verification.json.
python verify.py
