"""Fast checks of the FD reference solver. Run: pytest -q (from projects/pinn-cavity/).

Gate B of the merge gateway runs these tests on every pull request (about 15 s).

Governing equations (stream function-vorticity form, Re = 100, unit lid speed):
  dw/dt + u dw/dx + v dw/dy = (1/Re) lap(w),   lap(psi) = -w
Boundary conditions: psi = 0 on all walls, Thom's formula for wall vorticity.

The tests check three things:
  1. The solver gives the same psi_min that results/metrics.json quotes (33 and 65 grids).
     A change to the numerics that moves these values must also update the results.
  2. The observed order of accuracy from the 33, 65 and 129 grids is close to 2.
     The scheme is 2nd-order central differences, so p must be near 2.
  3. psi_min on the 65 grid is within 1% of Ghia et al. (1982).
"""
import json

import numpy as np
import pytest

import fd_solver

with open("results/metrics.json", encoding="utf-8") as f:
    CONV = json.load(f)["fd_convergence"]

GHIA_PSI_MIN = -0.103423


@pytest.fixture(scope="module")
def psi_min():
    return {N: fd_solver.solve(N, 100.0, verbose=False)["psi"].min() for N in (33, 65)}


@pytest.mark.parametrize("N", [33, 65])
def test_psi_min_matches_results_file(psi_min, N):
    assert psi_min[N] == pytest.approx(CONV["psi_min"][str(N)], rel=1e-9)


def test_observed_order_near_two(psi_min):
    p129 = CONV["psi_min"]["129"]
    p = np.log((psi_min[33] - psi_min[65]) / (psi_min[65] - p129)) / np.log(2)
    assert 1.8 < p < 2.2


def test_close_to_ghia(psi_min):
    assert abs(psi_min[65] - GHIA_PSI_MIN) / abs(GHIA_PSI_MIN) < 0.01
