"""Automatic tests for the solver core. Run: pytest -q (from projects/flood-sim/).

Gate 1 of the blueprint: mass conservation and lake at rest.
The last test breaks the solver on purpose. It shows that the lake test can fail.
"""
import numpy as np
import pytest

import cases
import swe2d
from analytic import stoker

REL_TOL = 1e-12     # relative volume error; machine precision is about 1e-16 per step


ORDERS = pytest.mark.parametrize("order", [1, 2])


@ORDERS
def test_lake_at_rest_with_dry_islands(order):
    out = cases.lake_at_rest(order=order)
    assert out["dry_fraction"] > 0.05          # the case really has wet/dry fronts
    assert out["max_speed"] < 1e-12
    assert out["max_eta_change"] < 1e-12
    assert out["volumes"]["clip"] == 0.0


@ORDERS
def test_mass_closed_basin_rain(order):
    out = cases.rain_basin(order=order)
    assert out["volumes"]["rain"] > 0
    assert abs(out["mass_error"]) / out["volumes"]["rain"] < REL_TOL
    assert out["volumes"]["clip"] == 0.0
    assert out["h"].min() >= 0.0


@ORDERS
def test_mass_open_slope_rain_infiltration(order):
    out = cases.open_slope(order=order)
    assert out["volumes"]["boundary"] < 0       # water leaves through the open side
    assert out["volumes"]["infil"] > 0
    assert abs(out["mass_error"]) / out["volumes"]["rain"] < REL_TOL
    assert out["volumes"]["clip"] == 0.0


def test_friction_cannot_reverse_flow():
    h = np.full((1, 4), 0.01)
    hu = np.full((1, 4), 0.05)                 # 5 m/s in 1 cm of water: huge friction
    z = np.zeros_like(h)
    bc = {"west": "open", "east": "open", "south": "wall", "north": "wall"}
    _, hu1, _, _ = swe2d.step(h, hu, 0 * h, z, 0.1, 1.0, 1.0, 1.0, bc, order=1)
    assert np.all(hu1 > 0) and np.all(hu1 < hu)


def _stoker_l1(nx, order):
    dx = 10.0 / nx
    x = (np.arange(nx) + 0.5) * dx
    h0 = np.where(x < 5.0, 0.005, 0.001)[None, :]
    bc = {"west": "open", "east": "open", "south": "wall", "north": "wall"}
    out = swe2d.run(h0, 0 * h0, 0 * h0, 0 * h0, dx, dx, 6.0, bc, order=order)
    return dx * np.abs(out["h"][0] - stoker(x, 6.0, 0.005, 0.001, 5.0)[0]).sum()


@ORDERS
def test_stoker_error_falls_with_refinement(order):
    assert _stoker_l1(200, order) < 0.8 * _stoker_l1(100, order)


@ORDERS
def test_lake_test_detects_missing_bed_slope(monkeypatch, order):
    """Mutation check: remove the hydrostatic reconstruction. The lake must start to move."""
    monkeypatch.setattr(swe2d, "_pad_bed", lambda z, bc: np.zeros((z.shape[0] + 2, z.shape[1] + 2)))
    out = cases.lake_at_rest(t_end=60.0, order=order)
    assert out["max_speed"] > 1e-3


def test_friction_decay_is_exact():
    """For constant h the semi-implicit friction update equals the exact solution."""
    h0, u0, n, T = 1.0, 2.0, 0.03, 600.0
    h = np.full((3, 3), h0)
    bc = {s: "open" for s in swe2d.SIDES}
    out = swe2d.run(h, h * u0, 0 * h, 0 * h, 1e5, 1e5, T, bc=bc, n=n, dt_max=30.0, order=1)
    exact = u0 / (1 + swe2d.G * n ** 2 * u0 * T / h0 ** (4 / 3))
    assert abs(out["hu"][0, 0] / out["h"][0, 0] - exact) / exact < 1e-13


def test_uniform_flow_matches_discrete_steady_state():
    """Slope S, Manning n, inflow q: the first-order solver must reach the predicted discrete state."""
    from verify_friction import discrete_steady
    S, n, q, L, dx = 1e-3, 0.03, 1.0, 5000.0, 50.0
    nx = int(L / dx)
    x = (np.arange(nx) + 0.5) * dx
    z = (S * (L - x))[None, :]
    h_n = (n * q / np.sqrt(S)) ** 0.6
    bc = {"west": "wall", "east": "open", "south": "wall", "north": "wall"}
    inflow = lambda t: ((np.array([0]), np.array([0])), q * dx)
    out = swe2d.run(np.full_like(z, h_n), q + 0 * z, 0 * z, z, dx, dx, 40000.0,
                    bc=bc, n=n, inflow=inflow, order=1)
    h_d, qc_d = discrete_steady(S, n, q, dx)
    mid = slice(nx // 3, 2 * nx // 3)
    assert np.abs(out["h"][0, mid] - h_d).max() < 1e-9
    assert np.abs(out["hu"][0, mid] - qc_d).max() < 1e-9
