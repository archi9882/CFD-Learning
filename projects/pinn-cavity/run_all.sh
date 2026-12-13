#!/usr/bin/env bash
# Reproduce every number and figure in this project's README.
# Run from any folder. Activate your Python environment first.
# Time on a laptop CPU: about 1.5 h for the PINN runs, a few minutes for FD.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p results figures
export PYTHONUNBUFFERED=1 DDE_BACKEND="${DDE_BACKEND:-tensorflow}"

# Step 1: classical FD reference (grid study at Re=100, reference at Re=1000).
for N in 33 65 129; do python fd_solver.py "$N" 100 > "results/fd_Re100_N$N.log" 2>&1; done
python fd_solver.py 257 1000 > results/fd_Re1000_N257.log 2>&1

# Step 2: PINN runs. Adam 10000 steps for all. L-BFGS steps match the README table.
LBFGS=5000 python pinn.py 100  re100_w1        1  10000 > results/re100_w1.log        2>&1
LBFGS=1500 python pinn.py 100  re100_w1_lb1500 1  10000 > results/re100_w1_lb1500.log 2>&1
LBFGS=1500 python pinn.py 100  re100_w10       10 10000 > results/re100_w10.log       2>&1
LBFGS=1500 python pinn.py 1000 re1000_w1       1  10000 > results/re1000_w1.log       2>&1

# Step 3: figures and results/metrics.json.
python analyze.py
