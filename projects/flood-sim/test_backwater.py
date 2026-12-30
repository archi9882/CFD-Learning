"""Tests for the sewer sink with outfall backwater (event.backwater_sink). Run: pytest -q test_backwater.py"""
import numpy as np

import event
import swe2d


def test_backwater_sink_rule():
    # Column 0 is the river (outfall of every street cell). Streets at z = 2 m, h = 0.1 m.
    zc = np.full((1, 3), 2.0)
    zc[0, 0] = 0.0
    wet = np.zeros((1, 3), dtype=bool)
    wet[0, 0] = True
    sink = event.backwater_sink(zc, wet, 36.0, z_out=0.6)
    i0 = 36.0 / 1000.0 / 3600.0
    h = np.array([[0.5, 0.1, 0.1]])                   # river level 0.5 m < z_out: free outfall
    assert np.allclose(sink(0.0, h), [0.0, i0, i0])   # no sink in the river cell
    h[0, 0] = 1.35                                     # river 1.35 m: dH / dH_free = 0.75 / 1.5
    assert np.allclose(sink(0.0, h)[0, 1:], i0 * np.sqrt(0.5))
    h[0, 0] = 2.2                                      # river above the street water level
    assert np.allclose(sink(0.0, h), 0.0)


def test_state_dependent_loss_keeps_mass_budget():
    # Lake at rest; the loss is a function of the depth. Volume lost = integral of the loss.
    z = np.zeros((4, 4))
    h = np.full((4, 4), 1.0)
    out = swe2d.run(h, 0 * h, 0 * h, z, 1.0, 1.0, 100.0, n=0.0, dt_max=1.0,
                    infil=lambda t, h: 1e-3 * h, backend="numpy")
    assert abs(out["mass_error"]) < 1e-12
    assert np.allclose(out["h"], np.exp(-0.1), rtol=1e-3)   # dh/dt = -1e-3 h
