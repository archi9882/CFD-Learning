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


BCS = [{s: "wall" for s in swe2d.SIDES},
       {"west": "open", "east": "wall", "south": "open", "north": "wall"},
       {"west": "outflow", "east": "outflow", "south": "outflow", "north": "outflow"}]


@pytest.mark.parametrize("bc", BCS)
@ORDERS
def test_numba_rhs_matches_numpy(bc, order):
    """The Numba kernel must reproduce the NumPy reference on random wet/dry states."""
    pytest.importorskip("numba")
    rng = np.random.default_rng(3)
    z = cases.bumpy_bed(30, 20, 20.0, seed=4)
    h = np.maximum(0.0, 0.6 - z) + 0.01 * rng.random(z.shape) * (z < 0.6)
    hu = 0.1 * rng.standard_normal(z.shape) * h
    hv = 0.1 * rng.standard_normal(z.shape) * h
    zp = swe2d._pad_bed(z, bc)
    a = swe2d._rhs(h, hu, hv, zp, 20.0, 15.0, bc, order, "numpy")
    b = swe2d._rhs(h, hu, hv, zp, 20.0, 15.0, bc, order, "numba")
    for x, y in zip(a[:3], b[:3]):
        assert np.abs(x - y).max() < 1e-14
    assert abs(a[3] - b[3]) < 1e-12


@ORDERS
def test_numba_run_matches_numpy(order):
    """Whole run with rain, friction and wet/dry: both backends give the same depths."""
    pytest.importorskip("numba")
    a = cases.rain_basin(t_end=1200.0, order=order, backend="numpy")
    b = cases.rain_basin(t_end=1200.0, order=order, backend="numba")
    assert a["steps"] == b["steps"]
    assert np.abs(a["h"] - b["h"]).max() < 1e-12
    assert abs(b["mass_error"]) / b["volumes"]["rain"] < REL_TOL


@ORDERS
def test_froude_similarity(monkeypatch, order):
    """A dam break over a bump with dry cells, and its copy at length scale s.

    bed, h and dx times s, t times sqrt(s), n times s^(1/6). The discrete scheme has no
    other scale, so h_s / s must equal h at the same scaled time. H_DRY is a length: it
    must be scaled too (EA Test 6A without this gives 7.8e-4 m difference).
    """
    s = 20.0
    nx, ny, dx = 60, 12, 0.1
    x = (np.arange(nx) + 0.5) * dx
    z = np.tile(0.05 * np.exp(-((x - 4.0) / 0.4) ** 2), (ny, 1))
    z[3:6, 40:44] = 1.0                                   # a block that stays dry
    h = np.where(x[None, :] < 2.0, 0.3, 0.0) * np.ones((ny, 1))
    h = np.maximum(h - z, 0.0)
    zero = np.zeros_like(h)
    a = swe2d.run(h, zero, zero, z, dx, dx, 2.0, n=0.01, order=order, backend="numpy")
    monkeypatch.setattr(swe2d, "H_DRY", swe2d.H_DRY * s)
    b = swe2d.run(h * s, zero, zero, z * s, dx * s, dx * s, 2.0 * s ** 0.5, n=0.01 * s ** (1 / 6),
                  order=order, backend="numpy")
    assert a["steps"] == b["steps"]
    assert np.abs(b["h"] / s - a["h"]).max() < 1e-12


# Forced water level ("stage"): the tide at the Love River mouth.

def _bumpy_bed(ny=20, nx=30):
    y, x = np.mgrid[0:ny, 0:nx]
    return 0.5 + 0.4 * np.sin(x / 3.0) * np.cos(y / 4.0)


@ORDERS
def test_stage_keeps_lake_at_rest(order):
    z = _bumpy_bed()
    level = 0.8                                  # some bumps stick out (wet/dry)
    h0 = np.maximum(level - z, 0.0)
    cells = (np.arange(z.shape[0]), np.zeros(z.shape[0], dtype=int))
    out = swe2d.run(h0, 0 * h0, 0 * h0, z, 1.0, 1.0, 20.0, n=0.03, order=order,
                    backend="numpy", stage=lambda t: (cells, level))
    assert (h0 == 0).any()
    assert np.abs(out["h"] - h0).max() < 1e-12
    assert np.hypot(out["hu"], out["hv"]).max() < 1e-12
    assert abs(out["volumes"]["stage"]) < 1e-9


@ORDERS
def test_stage_tide_mass_budget_and_basin_follows(order):
    """A slow tide on the west column fills and drains a closed basin.

    Period 2000 s >> basin crossing time 30 m / sqrt(9.81 * 0.5) = 14 s, so the basin
    level must follow the tide almost exactly (quasi-static limit).
    """
    z = _bumpy_bed()
    h0 = np.maximum(0.6 - z, 0.0)
    cells = (np.arange(z.shape[0]), np.zeros(z.shape[0], dtype=int))
    tide = lambda t: 0.6 + 0.2 * np.sin(2 * np.pi * t / 2000.0)
    probe = (np.array([10]), np.array([28]))
    out = swe2d.run(h0, 0 * h0, 0 * h0, z, 1.0, 1.0, 500.0, n=0.03, order=order,
                    backend="numpy", stage=lambda t: (cells, tide(t)), probes=probe,
                    probe_dt=50.0)
    assert out["volumes"]["stage"] > 0           # the rising tide brings water in
    assert abs(out["mass_error"]) / out["volumes"]["stage"] < REL_TOL
    eta_far = out["h"][10, 28] + z[10, 28]
    assert abs(eta_far - tide(out["t"])) < 0.01


@pytest.mark.skipif(not swe2d._HAVE_NUMBA, reason="numba not installed")
def test_stage_numba_matches_numpy():
    z = _bumpy_bed()
    h0 = np.maximum(0.6 - z, 0.0)
    cells = (np.arange(z.shape[0]), np.zeros(z.shape[0], dtype=int))
    st = lambda t: (cells, 0.6 + 0.2 * np.sin(2 * np.pi * t / 2000.0))
    a = swe2d.run(h0, 0 * h0, 0 * h0, z, 1.0, 1.0, 200.0, n=0.03, backend="numpy", stage=st)
    b = swe2d.run(h0, 0 * h0, 0 * h0, z, 1.0, 1.0, 200.0, n=0.03, backend="numba", stage=st)
    assert a["steps"] == b["steps"]
    assert np.abs(a["h"] - b["h"]).max() < 1e-10


# Outflow side: water may leave, never enter.

def _uphill_box(nx=40, ny=12):
    """Bowl: the bed rises 1:100 toward every edge. 'open' sides pull water in there."""
    y, x = np.mgrid[0:ny, 0:nx]
    return 0.01 * (np.abs(x - nx / 2) + np.abs(y - ny / 2))


@ORDERS
def test_outflow_lets_no_water_in(order):
    z = _uphill_box()
    bc = {s: "outflow" for s in swe2d.SIDES}
    out = swe2d.run(0 * z, 0 * z, 0 * z, z, 1.0, 1.0, 600.0, bc=bc, n=0.03,
                    rain=50e-3 / 3600, order=order, backend="numpy")
    assert out["volumes"]["boundary"] <= 0.0         # outflow only
    assert abs(out["mass_error"]) / out["volumes"]["rain"] < REL_TOL
    # Contrast: with 'open' sides the uphill edges bring water in (the bug found on the
    # Kaohsiung box). This shows that the test can fail.
    bad = swe2d.run(0 * z, 0 * z, 0 * z, z, 1.0, 1.0, 600.0, bc={s: "open" for s in swe2d.SIDES},
                    n=0.03, rain=50e-3 / 3600, order=order, backend="numpy")
    assert bad["volumes"]["boundary"] > 0.0


@ORDERS
def test_outflow_keeps_lake_at_rest(order):
    z = _bumpy_bed()
    h0 = np.maximum(0.8 - z, 0.0)
    bc = {s: "outflow" for s in swe2d.SIDES}
    out = swe2d.run(h0, 0 * h0, 0 * h0, z, 1.0, 1.0, 20.0, bc=bc, n=0.03, order=order,
                    backend="numpy")
    assert np.abs(out["h"] - h0).max() < 1e-12
    assert abs(out["volumes"]["boundary"]) < 1e-12


@pytest.mark.skipif(not swe2d._HAVE_NUMBA, reason="numba not installed")
@ORDERS
def test_outflow_numba_run_matches_numpy(order):
    z = _uphill_box()
    bc = {s: "outflow" for s in swe2d.SIDES}
    kw = dict(bc=bc, n=0.03, rain=50e-3 / 3600, order=order)
    a = swe2d.run(0 * z, 0 * z, 0 * z, z, 1.0, 1.0, 300.0, backend="numpy", **kw)
    b = swe2d.run(0 * z, 0 * z, 0 * z, z, 1.0, 1.0, 300.0, backend="numba", **kw)
    assert a["steps"] == b["steps"]
    assert np.abs(a["h"] - b["h"]).max() < 1e-12
    assert abs(a["volumes"]["boundary"] - b["volumes"]["boundary"]) < 1e-9
