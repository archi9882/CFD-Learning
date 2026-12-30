"""Diagnostic 1: does the model river rise more in Gaemi than in 2025-07-06?

Question: the best constant sewer sink was 15 mm/h for Gaemi and 40 mm/h for 2025-07-06
(round 1, CALVAL_PLAN.md). One possible cause is outfall backwater: a high river level cuts
the sewer flow. This can only be the cause if the model river is clearly higher at the outfalls
in Gaemi. This script measures that. It changes no model setting.

Model: event.simulate with the round 1 settings (2D shallow water equations,
dh/dt + div(hU) = R - I, constant sink I = q_s = 15 mm/h outside the river, sea level 0.6 m,
Manning n = 0.03). Outfall of a sensor = the nearest river cell (event.outfall_cells).
Recorded: river level eta = h + z at each outfall cell, every 5 min.

Usage (from projects/flood-sim/):
    python diag_river.py run      # 2 runs, about 45 min -> results/diag_river.json, .npz
    python diag_river.py report   # table and figures/17_diag_river.png
"""
import json
import sys

import numpy as np

import catchment
import event

EVENTS = ["kaemi", "ev20250706"]
Q_S = 15.0
TIDE = 0.6


def forcing(name):
    """Rain field, sensors and run hours of one event."""
    folder, t0, hours = (event.GAEMI_DIR, event.GAEMI_T0, 20.0) if name == "kaemi" else event.event_info(name)
    t_end, dep, st = event.gaemi_rain10(t0, folder)
    return event.rain_field(t_end, dep, st, period=600.0), event.gaemi_sensors(t0, folder=folder), hours


def outfall_probes(z, sens):
    """Outfall cell (row, col) of each sensor."""
    _, wet, _ = event.condition_bed(z)
    jj, ii = event.outfall_cells(wet)
    cells = [event.cell_of(s["x"], s["y"]) for s in sens]
    return np.array([jj[c] for c in cells]), np.array([ii[c] for c in cells])


def run():
    z = catchment.read_moi()
    out_json, arrays = {}, {}
    for name in EVENTS:
        rain, sens, hours = forcing(name)
        probes = outfall_probes(z, sens)
        out, zc, _ = event.simulate(z, rain, lambda t: TIDE, hours * 3600.0, sewer_mm_h=Q_S,
                                    probes=probes, probe_dt=300.0)
        eta = out["probes"]["h"] + zc[probes][None, :]
        names = [s["name"] for s in sens]
        out_json[name] = {"hours": hours, "q_s_mm_h": Q_S, "sea_level_m": TIDE,
                          "outfall_cell": {n: [int(a), int(b)] for n, a, b in zip(names, *probes)},
                          "outfall_bed_m": {n: float(v) for n, v in zip(names, zc[probes])},
                          "outfall_peak_level_m": {n: float(v) for n, v in zip(names, eta.max(axis=0))}}
        arrays[f"{name}_t"] = out["probes"]["t"]
        arrays[f"{name}_eta"] = eta
        print(name, json.dumps(out_json[name]["outfall_peak_level_m"], indent=1))
    with open("results/diag_river.json", "w") as f:
        json.dump(out_json, f, indent=1)
    np.savez_compressed("results/diag_river.npz", **arrays)


def report():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    res = json.load(open("results/diag_river.json"))
    d = np.load("results/diag_river.npz")
    names = sorted(set(res[EVENTS[0]]["outfall_peak_level_m"]) & set(res[EVENTS[1]]["outfall_peak_level_m"]))
    print("| sensor | outfall bed [m] | Gaemi peak level [m] | 2025-07-06 peak level [m] |")
    print("|---|---|---|---|")
    for n in names:
        print(f"| {n} | {res['kaemi']['outfall_bed_m'][n]:.2f} | {res['kaemi']['outfall_peak_level_m'][n]:.2f} "
              f"| {res['ev20250706']['outfall_peak_level_m'][n]:.2f} |")
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.5), sharey=True)
    for a, name in zip(ax, EVENTS):
        a.plot(d[f"{name}_t"] / 3600.0, d[f"{name}_eta"], lw=0.8)
        a.axhline(TIDE, color="k", ls=":", lw=0.8)
        a.set_title(f"{name}: river level at the outfall of each sensor")
        a.set_xlabel("hours from t0")
    ax[0].set_ylabel("river level [m TWVD2001]")
    fig.tight_layout()
    fig.savefig("figures/17_diag_river.png", dpi=110)


if __name__ == "__main__":
    {"run": run, "report": report}[sys.argv[1]]()
