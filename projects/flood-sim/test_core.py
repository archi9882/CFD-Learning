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


def test_lake_at_rest_with_dry_islands():
    out = cases.lake_at_rest()
    assert out["dry_fraction"] > 0.05          # the case really has wet/dry fronts
    assert out["max_speed"] < 1e-12
    assert out["max_eta_change"] < 1e-12
    assert out["volumes"]["clip"] == 0.0


def test_mass_closed_basin_rain():
    out = cases.rain_basin()
    assert out["volumes"]["rain"] > 0
    assert abs(out["mass_error"]) / out["volumes"]["rain"] < REL_TOL
    assert out["volumes"]["clip"] == 0.0
    assert out["h"].min() >= 0.0


def test_mass_open_slope_rain_infiltration():
    out = cases.open_slope()
    assert out["volumes"]["boundary"] < 0       # water leaves through the open side
    assert out["volumes"]["infil"] > 0
    assert abs(out["mass_error"]) / out["volumes"]["rain"] < REL_TOL
    assert out["volumes"]["clip"] == 0.0


def test_friction_cannot_reverse_flow():
    h = np.full((1, 4), 0.01)
    hu = np.full((1, 4), 0.05)                 # 5 m/s in 1 cm of water: huge friction
    z = np.zeros_like(h)
    bc = {"west": "open", "east": "open", "south": "wall", "north": "wall"}
    _, hu1, _, _ = swe2d.step(h, hu, 0 * h, z, 0.1, 1.0, 1.0, 1.0, bc)
    assert np.all(hu1 > 0) and np.all(hu1 < hu)


def _stoker_l1(nx):
    dx = 10.0 / nx
    x = (np.arange(nx) + 0.5) * dx
    h0 = np.where(x < 5.0, 0.005, 0.001)[None, :]
    bc = {"west": "open", "east": "open", "south": "wall", "north": "wall"}
    out = swe2d.run(h0, 0 * h0, 0 * h0, 0 * h0, dx, dx, 6.0, bc)
    return dx * np.abs(out["h"][0] - stoker(x, 6.0, 0.005, 0.001, 5.0)[0]).sum()


def test_stoker_error_falls_with_refinement():
    assert _stoker_l1(200) < 0.8 * _stoker_l1(100)


def test_lake_test_detects_missing_bed_slope(monkeypatch):
    """Mutation check: remove the hydrostatic reconstruction. The lake must start to move."""
    original = swe2d._face_fluxes

    def broken(hp, zp, up, vp, axis):
        return original(hp, np.zeros_like(zp), up, vp, axis)   # solver no longer sees the bed

    monkeypatch.setattr(swe2d, "_face_fluxes", broken)
    out = cases.lake_at_rest(t_end=60.0)
    assert out["max_speed"] > 1e-3
