#!/usr/bin/env bash
# Reproduce every number and figure in this project's README.
# Run from any folder. Activate your Python environment first (needs anuga for gate 2c).
# Time with numba on 4 cores: about 1.5 hours for steps 1-2 (Test 5 is the longest part), 3.5 hours for step 3. ANUGA results are cached in results/*.npz.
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

# Step 3: real catchment (Kaohsiung Sanmin, Typhoon Gaemi). About 3.5 hours more with Numba on 4 cores.
python -m pytest -q test_metrics.py      # metrics and bed-conditioning tests
python catchment.py kaohsiung moi        # bed checks of the 20 m DTM crop
python event.py synthetic 1              # pipeline test with a made-up storm (~2 min)
python event.py gaemi 20 0.6 0           # no sewer, sea level 0.6 m (assumed), official 10 min rain
python event.py gaemi 20 0.6 20          # sewer as a 20 mm/h sink
python event.py gaemi 20 1.36 20         # the same with sea level 1.36 m
python event.py design                   # Kaohsiung design rain (NLMA guide table 3-4)
python event.py gaemi 20 0.6 64.5        # sink = design capacity, 5 yr, t_c 60 min, C 0.79
python event.py gaemi 20 0.6 45.7        # sink = design capacity, 2 yr
python bridges.py check                  # carve cells against OSM bridges and waterways
python bridges.py rerun 20               # 20 mm/h run without the suspect carve cells
python event.py gaemi 20 0.6 0 hourly    # cross-check runs with the hourly rain copy
python event.py gaemi 20 0.6 20 hourly
python event.py gaemi 20 1.36 20 hourly
