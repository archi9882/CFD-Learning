"""Diagnostics 2 and 3: what in the rain separates the events? Rain data only, no model run.

Diagnostic 2 (sewer storage). A constant sink q removes at most q from each cell. The rain that
falls faster than q stays on the street: excess(q) = sum over intervals of max(i - q, 0) dt
[mm]. If the real sewers also store water (pipe volume S [mm]), a street floods only when the
excess is larger than S. Then short bursts with a small excess do not flood, long storms do.
This script gives the excess for each event, with the cell mean over the box and the cell maximum.

Diagnostic 3 (rain field). The model spreads 14 gauges by inverse distance squared. A small
convective cell can be strong at one gauge and absent at the next. The script gives the number
of gauges inside the box, the ratio of the highest gauge to the gauge mean at the peak interval,
and the peak box-mean and peak cell intensity.

Observed and model flood counts come from the round 1 runs at q_s = 15 mm/h (results/).

Usage (from projects/flood-sim/):
    python diag_rain.py      # Markdown tables -> results/diag_rain.json
"""
import json

import numpy as np

import catchment
import event

EVENTS = ["kaemi", "ev20250706", "krathon", "ev20250826", "ev20230915",
          "ev20230604", "ev20240707", "ev20241115"]
Q = [15.0, 40.0]
DT = 600.0
THR = 0.10


def in_box(x, y):
    size = catchment.N * event.DX
    return event.X0 <= x < event.X0 + size and event.Y0 <= y < event.Y0 + size


def rain_stats(name):
    folder, t0, hours = (event.GAEMI_DIR, event.GAEMI_T0, 20.0) if name == "kaemi" else event.event_info(name)
    t_end, dep, st = event.gaemi_rain10(t0, folder)
    rain = event.rain_field(t_end, dep, st, period=DT)
    ends = t_end[(t_end > 0) & (t_end <= hours * 3600.0 + 1e-6)]
    field = np.array([np.broadcast_to(rain(t - 1.0), (catchment.N, catchment.N)) for t in ends]) * 3.6e6
    box_mean = field.mean(axis=(1, 2))                                   # mm/h
    k = int(np.argmax(box_mean))
    g = np.array([dep[s][np.searchsorted(t_end, ends[k])] for s in dep]) * 6.0   # mm/h
    out = {"hours": hours, "rain_box_mean_mm": float(box_mean.sum() * DT / 3600.0),
           "peak_box_mean_mm_h": float(box_mean[k]), "peak_cell_mm_h": float(field.max()),
           "hours_box_mean_above_15": float((box_mean > 15.0).sum() * DT / 3600.0),
           "gauges_in_box": sum(in_box(*st[s]) for s in dep),
           "peak_gauge_max_over_mean": float(np.nanmax(g) / np.nanmean(g))}
    for q in Q:
        ex = (np.maximum(field - q, 0.0) * DT / 3600.0).sum(axis=0)       # mm per cell
        out[f"excess_{q:g}_mean_mm"] = float(ex.mean())
        out[f"excess_{q:g}_max_mm"] = float(ex.max())
    return out


def floods(name):
    tag = f"{'gaemi' if name == 'kaemi' else name}_tide0.6_sewer15_r10"
    rows = json.load(open(f"results/event_{tag}.json"))["per_sensor"]
    o = [r["obs_peak_m"] >= THR for r in rows]
    m = [r["model_peak_street_m"] >= THR for r in rows]
    return {"sensors": len(rows), "obs_flooded": sum(o),
            "model15_false_alarms": sum(mm and not oo for mm, oo in zip(m, o))}


def main():
    res = {n: {**rain_stats(n), **floods(n)} for n in EVENTS}
    with open("results/diag_rain.json", "w") as f:
        json.dump(res, f, indent=1)
    cols = ["hours", "rain_box_mean_mm", "peak_box_mean_mm_h", "peak_cell_mm_h", "hours_box_mean_above_15",
            "excess_15_mean_mm", "excess_15_max_mm", "excess_40_mean_mm", "excess_40_max_mm",
            "gauges_in_box", "peak_gauge_max_over_mean", "sensors", "obs_flooded", "model15_false_alarms"]
    print("| event | " + " | ".join(cols) + " |")
    print("|---" * (len(cols) + 1) + "|")
    for n, r in res.items():
        print(f"| {n} | " + " | ".join(f"{r[c]:.1f}" if isinstance(r[c], float) else str(r[c]) for c in cols) + " |")


if __name__ == "__main__":
    main()
