"""Tests for metrics.py and the event.py helpers. Run: pytest -q test_metrics.py"""
import numpy as np

import event
import metrics


def test_first_crossing_interpolates():
    t = [0.0, 10.0, 20.0]
    assert metrics.first_crossing(t, [0.0, 0.2, 0.4], 0.1) == 5.0
    assert np.isnan(metrics.first_crossing(t, [0.0, 0.05, 0.0], 0.1))
    assert metrics.first_crossing(t, [0.3, 0.2, 0.4], 0.1) == 0.0


def test_contingency_counts():
    c = metrics.contingency([1, 1, 0, 0, 1], [1, 0, 1, 0, 1])
    assert (c["hits"], c["false_alarms"], c["misses"], c["correct_negatives"]) == (2, 1, 1, 1)
    assert c["csi"] == 0.5
    assert c["pod"] == 2 / 3
    assert c["far"] == 1 / 3


def test_compare_perfect_and_shifted():
    t = np.arange(0, 3600.0, 60.0)
    d = np.maximum(0.0, 0.5 - np.abs(t - 1800.0) / 1800.0)       # peak 0.5 m at 1800 s
    sensors = [{"name": "a", "t": t, "depth": d}, {"name": "b", "t": t, "depth": 0 * d}]
    rows, s = metrics.compare(sensors, t, {"a": d, "b": 0 * d})
    assert s["peak_depth"]["rmse"] == 0.0
    assert s["contingency"]["csi"] == 1.0
    assert s["arrival_time_s"]["bias"] == 0.0
    # Model 600 s late and 0.1 m too deep at sensor a.
    late = np.interp(t - 600.0, t, d) * 1.2
    rows, s = metrics.compare(sensors, t, {"a": late, "b": 0 * d})
    assert abs(rows[0]["model_peak_m"] - rows[0]["obs_peak_m"] - 0.1) < 1e-12
    assert abs(s["peak_depth"]["bias"] - 0.05) < 1e-12      # mean over a (0.1) and b (0)
    assert s["peak_time_s"]["bias"] == 600.0


def test_fill_from_does_not_flood_behind_a_levee():
    z = np.array([[0.0, 0.0, 2.0, -1.0]])        # sea | levee | low polder
    h = event.fill_from(z, (np.array([0]), np.array([0])), 0.5)
    assert h.tolist() == [[0.5, 0.5, 0.0, 0.0]]


def test_river_network_opens_a_bridge():
    """Channel at 0.1 m with a 3 m bridge deck in one row: the bridge cell is carved."""
    z = np.full((12, 7), 3.0)
    z[:, 3] = 0.1
    z[6, 3] = 3.0                                  # bridge deck
    channel, carve, report = event.river_network(z, level=0.8, min_size=3)
    assert carve.sum() == 1 and carve[6, 3]
    assert channel[11, 3]                          # the upstream reach joins the network
    zc, wet, info = event.condition_bed(z, min_size=3)
    assert zc[6, 3] == 0.1 and info["carved_cells"] == 1


def test_rain_field_idw_and_hours():
    t_end = np.array([3600.0, 7200.0])
    one = event.rain_field(t_end, {"a": np.array([36.0, 72.0])})
    assert abs(one(10.0) - 0.01 / 1000) < 1e-15            # 36 mm/h = 1e-5 m/s
    assert abs(one(5000.0) - 0.02 / 1000) < 1e-15
    assert one(8000.0) == 0.0
    st = {"a": (event.X0 + 10.0, event.Y0 + 10.0), "b": (event.X0 + 4990.0, event.Y0 + 4990.0)}
    two = event.rain_field(t_end, {"a": np.array([36.0, 0.0]), "b": np.array([0.0, np.nan])}, st)
    f = two(10.0)
    assert f[0, 0] > 0.99 * 1e-5 and f[-1, -1] < 0.01 * 1e-5
    assert np.allclose(two(5000.0), 0.0)                    # b missing: only a (0 mm) counts


def test_river_network_opens_a_diagonal_channel():
    """A 45-degree channel touches only at corners. Each corner contact gets one carved cell."""
    z = np.full((10, 10), 3.0)
    for k in range(10):
        z[k, k] = 0.1                              # diagonal channel from the south-west corner
    channel, carve, report = event.river_network(z, level=0.8, min_size=3)
    assert channel.sum() == 10
    assert carve.sum() == 9                        # one face link per corner contact
    zc, wet, info = event.condition_bed(z, min_size=3)
    filled = __import__("catchment").fill_depressions(zc)
    assert np.allclose(filled[wet], zc[wet])       # no closed pits left along the channel


def test_design_intensity_matches_guide_table():
    # NLMA storm sewer design guide (2020), table 3-4, Kaohsiung, WRA fits. The guide prints
    # i at 10-120 min. The 3 yr row matches to 0.1 mm/h. The 2 and 5 yr rows differ by up to
    # 0.9 mm/h, because the guide rounds A, B and c.
    t = [10, 20, 30, 40, 60, 90, 120]
    guide = {2: [116.3, 93.9, 80.2, 70.7, 58.4, 47.4, 40.6],
             3: [110.4, 89.3, 76.1, 67.0, 55.0, 44.4, 37.8],
             5: [133.0, 116.6, 104.5, 95.2, 81.7, 68.4, 59.6]}
    tol = {2: 1.0, 3: 0.051, 5: 1.0}
    for T, row in guide.items():
        assert np.allclose(event.design_intensity(t, T), row, atol=tol[T])


def test_bridge_class_beats_waterway():
    import bridges
    line = np.array([[0.0, 0.0], [100.0, 0.0]])
    lines = [{"role": "waterway", "kind": "river", "name": "r", "tunnel": "", "xy": line},
             {"role": "bridge", "kind": "primary", "name": "b", "tunnel": "", "xy": line + [0, 10]}]
    cls, d, name = bridges.classify(lines, np.array([50.0, 50.0]), np.array([0.0, 200.0]))
    assert [bridges.CLASSES[c] for c in cls] == ["bridge", "none"]
    assert d[0] == 10.0 and name[0] == "primary b"


def test_sewer_sink_leaves_the_river_alone():
    # Requirement (2026-12-29 fix): sewers drain streets, not the river. With no rain, only the
    # river holds water, so even a huge sink must remove nothing.
    import catchment
    z = catchment.read_moi()
    out, zc, info = event.simulate(z, lambda t: 0.0, lambda t: 0.6, 60.0, sewer_mm_h=1e5)
    assert out["volumes"]["infil"] == 0.0
    assert info["initial_volume_m3"] > 0.0
