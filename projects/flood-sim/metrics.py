"""Validation metrics: compare a model run with flood sensor records.

The sensor gives water depth above the local road surface at one point, about every
10 minutes. The model gives the mean depth in a 20 m x 20 m cell. So the two are not the
same quantity: a sensor at a road low point can read more than the cell mean. The
comparison therefore uses two model values for each sensor:
    centre  the cell that holds the sensor coordinates
    best    the deepest of the 3 x 3 cells around it (coordinates and road position are
            uncertain by about one cell)

Metrics:
    peak depth error    model peak - observed peak [m]: bias, MAE, RMSE over the sensors
    contingency (CSI)   a sensor is "flooded" if its peak >= threshold (default 0.10 m).
                        hits H, misses M, false alarms F:
                        CSI = H / (H + M + F), POD = H / (H + M), FAR = F / (H + F)
    arrival time        first time that the depth reaches the threshold; error = model - obs
    peak time           time of the peak; error = model - obs

Usage: imported by event.py. Tests: test_metrics.py.
"""
import numpy as np


def first_crossing(t, depth, threshold):
    """First time with depth >= threshold, with linear interpolation. NaN if never."""
    t = np.asarray(t, dtype=float)
    d = np.asarray(depth, dtype=float)
    ok = ~np.isnan(d)
    t, d = t[ok], d[ok]
    above = np.nonzero(d >= threshold)[0]
    if len(above) == 0:
        return np.nan
    k = above[0]
    if k == 0:
        return float(t[0])
    t0, t1, d0, d1 = t[k - 1], t[k], d[k - 1], d[k]
    return float(t0 + (threshold - d0) / (d1 - d0) * (t1 - t0))


def peak(t, depth):
    """(peak depth, time of peak). NaN values are left out."""
    d = np.asarray(depth, dtype=float)
    if np.all(np.isnan(d)):
        return np.nan, np.nan
    k = int(np.nanargmax(d))
    return float(d[k]), float(np.asarray(t, dtype=float)[k])


def contingency(model_wet, obs_wet):
    """Hits, misses, false alarms, correct negatives, and CSI, POD, FAR (NaN if undefined)."""
    m = np.asarray(model_wet, dtype=bool)
    o = np.asarray(obs_wet, dtype=bool)
    H, M = int((m & o).sum()), int((~m & o).sum())
    F, C = int((m & ~o).sum()), int((~m & ~o).sum())

    def ratio(a, b):
        return a / b if b > 0 else float("nan")
    return {"hits": H, "misses": M, "false_alarms": F, "correct_negatives": C,
            "csi": ratio(H, H + M + F), "pod": ratio(H, H + M), "far": ratio(F, H + F)}


def errors(model, obs):
    """Bias, MAE, RMSE of model - obs (NaN pairs are left out)."""
    e = np.asarray(model, dtype=float) - np.asarray(obs, dtype=float)
    e = e[~np.isnan(e)]
    if len(e) == 0:
        return {"n": 0, "bias": np.nan, "mae": np.nan, "rmse": np.nan}
    return {"n": int(len(e)), "bias": float(e.mean()), "mae": float(np.abs(e).mean()),
            "rmse": float(np.sqrt((e ** 2).mean()))}


def compare(sensors, t_model, h_model, threshold=0.10):
    """Compare model series with sensor series.

    sensors: list of dicts with "name", "t" [s] and "depth" [m] (observed series).
    t_model: (nt,) [s]; h_model: {name: (nt,) model depth [m]}.
    Returns per-sensor rows and the summary metrics.
    """
    rows = []
    for s in sensors:
        hm = h_model[s["name"]]
        po, tpo = peak(s["t"], s["depth"])
        pm, tpm = peak(t_model, hm)
        rows.append({"name": s["name"], "obs_peak_m": po, "model_peak_m": pm,
                     "obs_peak_t_s": tpo, "model_peak_t_s": tpm,
                     "obs_arrival_t_s": first_crossing(s["t"], s["depth"], threshold),
                     "model_arrival_t_s": first_crossing(t_model, hm, threshold)})
    col = lambda k: np.array([r[k] for r in rows], dtype=float)
    obs_wet = col("obs_peak_m") >= threshold
    mod_wet = col("model_peak_m") >= threshold
    both = obs_wet & mod_wet
    summary = {"threshold_m": threshold, "sensors": len(rows),
               "peak_depth": errors(col("model_peak_m"), col("obs_peak_m")),
               "contingency": contingency(mod_wet, obs_wet),
               "arrival_time_s": errors(col("model_arrival_t_s")[both], col("obs_arrival_t_s")[both]),
               "peak_time_s": errors(col("model_peak_t_s")[both], col("obs_peak_t_s")[both])}
    return rows, summary
