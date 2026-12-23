#!/usr/bin/env bash
# Reproduce every number and figure in this project's README.
# Run from any folder. Activate your Python environment first (needs anuga for gate 2c).
# Time with numba on 4 cores: about 1.5 hours (Test 5 is the longest part). ANUGA results are cached in results/*.npz.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p results figures

python -m pytest -q test_core.py         # gate 1 + regression tests, both orders (~20 s)
python verify.py                         # gate 1 numbers, gate 2a dam breaks, speed
python verify_friction.py                # gate 2b friction: decay and normal depth
python verify_rain_slope.py --anuga      # gate 2b thin rain-fed film on a slope
python anuga_check.py                    # gate 2c cross-check with ANUGA (rain basin)
python ea_tests.py test4 test2 test2study # gate 2d Environment Agency tests 2, 4 (downloads data)
python ea_dambreak.py                    # gate 2e Environment Agency tests 5, 6A, 6B + similarity
