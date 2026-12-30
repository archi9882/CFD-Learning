"""Calibration and validation of the sewer sink rate on the Kaohsiung events (CALVAL_PLAN.md).

Model: event.py (2D shallow water equations with rain R and a sewer sink q_s outside the river):
    dh/dt + div(h U) = R - min(q_s, available water)
Only q_s [mm/h] is calibrated. Manning n = 0.03 and sea level 0.6 m TWVD2001 are fixed.

Sensor model value: depth above the local street level (event.level_series). The plan fixes
the objective and the pass criteria; this script only applies them.

Round 2 (CALVAL_PLAN_2.md): the same steps with the outfall backwater rule on the sink
(event.backwater_sink) and a wider grid. Add --bw to each command. Round 2 writes
results/calval2_*.json and figures/16_calval_bw.png; round 1 files stay as they are.

Usage (from projects/flood-sim/):
    python calval.py calibrate [--bw]   # grid runs on kaemi and ev20250706 -> results/calval_calibration.json
    python calval.py validate [--bw]    # q_s from that file, fixed; 6 validation events -> results/calval_validation.json
    python calval.py report [--bw]      # Markdown tables and figures/15_calval.png
"""
import json
import os
import sys

import numpy as np

import event

GRID = [10.0, 15.0, 20.0, 25.0, 30.0, 40.0]
CAL = ["kaemi", "ev20250706"]
VAL_FLOOD = ["krathon", "ev20250826", "ev20230915"]
VAL_DRY = ["ev20230604", "ev20240707", "ev20241115"]
THR = 0.10
TIDE = 0.6
BW = "--bw" in sys.argv
if BW:                                   # round 2 (CALVAL_PLAN_2.md)
    GRID = [15.0, 20.0, 30.0, 40.0, 50.0, 65.0]
OUT = "calval2" if BW else "calval"
FIG = "figures/16_calval_bw.png" if BW else "figures/15_calval.png"


def tag(ev, q):
    return f"{'gaemi' if ev == 'kaemi' else ev}_tide{TIDE:g}_sewer{q:g}_r10" + ("_bw" if BW else "")


def run(ev, q, hours=None):
    if not os.path.exists(f"results/event_{tag(ev, q)}.json") or "--rerun" in sys.argv:
        event.gaemi(hours, TIDE, q, event=ev, backwater=BW)
    return json.load(open(f"results/event_{tag(ev, q)}.json"))


def rows(res, value="street"):
    """(name, observed peak, model peak) for each reporting box sensor."""
    k = "model_peak_street_m" if value == "street" else "model_peak_m"
    return [(r["name"], r["obs_peak_m"], r[k]) for r in res["per_sensor"]]


def errors(rs):
    return [abs(m - o) for _, o, m in rs]


def judge(rs, flood, drop=()):
    """Pass or fail of one validation event (CALVAL_PLAN.md)."""
    rs = [r for r in rs if r[0] not in drop]
    o = np.array([r[1] for r in rs]) >= THR
    m = np.array([r[2] for r in rs]) >= THR
    H, M, F = int((m & o).sum()), int((~m & o).sum()), int((m & ~o).sum())
    e = np.array(errors(rs))
    out = {"sensors": len(rs), "obs_flooded": int(o.sum()), "model_flooded": int(m.sum()),
           "hits": H, "misses": M, "false_alarms": F,
           "frac_within_0p10m": float((e <= 0.10).mean()), "peak_mae_m": float(e.mean()),
           "peak_bias_m": float(np.mean([r[2] - r[1] for r in rs]))}
    if flood:
        pod = H / (H + M) if H + M else float("nan")
        far = F / (H + F) if H + F else float("nan")
        p1 = out["frac_within_0p10m"] >= 0.5
        p2 = (H + M > 0) and (H + F > 0) and pod >= 2 / 3 and far <= 0.5
        out.update({"pod": pod, "far": far, "P1_depth": bool(p1), "P2_flooded": bool(p2),
                    "pass": bool(p1 and p2)})
    else:
        out["pass"] = F <= 1
    return out


def calibrate():
    table = []
    for q in GRID:
        r = {ev: run(ev, q) for ev in CAL}
        e = {ev: errors(rows(r[ev])) for ev in CAL}
        pooled = [x for ev in CAL for x in e[ev]]
        table.append({"q_s_mm_h": q, "pooled_peak_mae_m": float(np.mean(pooled)),
                      **{f"{ev}_peak_mae_m": float(np.mean(e[ev])) for ev in CAL},
                      **{f"{ev}_sensors": len(e[ev]) for ev in CAL},
                      **{f"{ev}_csi": r[ev]["compare_street_level"]["contingency"]["csi"] for ev in CAL},
                      **{f"{ev}_sink_over_rain": r[ev]["sewer_sink_m3"] / r[ev]["rain_m3"] for ev in CAL},
                      **{f"{ev}_outfall_peak_max_m": max(r[ev]["outfall_peak_level_m"].values())
                         for ev in CAL if "outfall_peak_level_m" in r[ev]}})
    best = min(table, key=lambda t: t["pooled_peak_mae_m"])["q_s_mm_h"]
    each = {ev: min(table, key=lambda t: t[f"{ev}_peak_mae_m"])["q_s_mm_h"] for ev in CAL}
    out = {"grid_mm_h": GRID, "events": CAL, "objective": "pooled street-level peak MAE",
           "q_s_calibrated_mm_h": best, "best_each_event_mm_h": each,
           "stationary_within_10mm_h": bool(abs(each[CAL[0]] - each[CAL[1]]) <= 10.0), "table": table}
    with open(f"results/{OUT}_calibration.json", "w") as f:
        json.dump(out, f, indent=1)
    print(json.dumps(out, indent=1))


def validate():
    cal = json.load(open(f"results/{OUT}_calibration.json"))
    q = cal["q_s_calibrated_mm_h"]
    out = {"q_s_mm_h": q, "events": {}}
    for ev in VAL_FLOOD + VAL_DRY:
        res = run(ev, q)
        flood = ev in VAL_FLOOD
        out["events"][ev] = {"role": "flood" if flood else "no flood",
                             "street": judge(rows(res), flood),
                             "centre_cell": judge(rows(res, "centre"), flood),
                             "csi_street": res["compare_street_level"]["contingency"]["csi"],
                             "arrival_bias_h_street": res["compare_street_level"]["arrival_time_s"]["bias"] / 3600}
        if ev == "krathon":
            out["events"][ev]["street_without_FL0003"] = judge(rows(res), True, drop=("3972500FL0003",))
    for ev in CAL:                                     # calibration events, for reference only
        res = run(ev, q)
        out.setdefault("calibration_events_for_reference", {})[ev] = judge(rows(res), True)
    nf = sum(out["events"][e]["street"]["pass"] for e in VAL_FLOOD)
    nd = sum(out["events"][e]["street"]["pass"] for e in VAL_DRY)
    out.update({"flood_events_passed": nf, "dry_events_passed": nd, "validation_pass": nf >= 2 and nd >= 2})
    with open(f"results/{OUT}_validation.json", "w") as f:
        json.dump(out, f, indent=1, default=float)
    print(json.dumps(out, indent=1, default=float))


def report():
    cal = json.load(open(f"results/{OUT}_calibration.json"))
    print("| q_s [mm/h] | pooled peak MAE [m] | " + " | ".join(f"{e} MAE [m] | {e} CSI" for e in CAL) + " |")
    print("|---" * (2 + 2 * len(CAL)) + "|")
    for t in cal["table"]:
        print(f"| {t['q_s_mm_h']:g} | {t['pooled_peak_mae_m']:.3f} | " +
              " | ".join(f"{t[f'{e}_peak_mae_m']:.3f} | {t[f'{e}_csi']:.2f}" for e in CAL) + " |")
    if not os.path.exists(f"results/{OUT}_validation.json"):
        return
    val = json.load(open(f"results/{OUT}_validation.json"))
    print()
    print("| event | role | sensors | obs flooded | model flooded | H/M/F | within 0.10 m | peak MAE [m] "
          "| peak bias [m] | pass |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for ev, v in val["events"].items():
        s = v["street"]
        print(f"| {ev} | {v['role']} | {s['sensors']} | {s['obs_flooded']} | {s['model_flooded']} | "
              f"{s['hits']}/{s['misses']}/{s['false_alarms']} | {s['frac_within_0p10m']:.2f} | "
              f"{s['peak_mae_m']:.3f} | {s['peak_bias_m']:+.3f} | {'yes' if s['pass'] else 'no'} |")
    figure(cal, val)


def figure(cal, val):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 2, figsize=(13, 5))
    g = [t["q_s_mm_h"] for t in cal["table"]]
    ax[0].plot(g, [t["pooled_peak_mae_m"] for t in cal["table"]], "k-o", label="both events (objective)")
    for e, st in zip(CAL, ["b--s", "c--^"]):
        ax[0].plot(g, [t[f"{e}_peak_mae_m"] for t in cal["table"]], st, label=e)
    ax[0].axvline(cal["q_s_calibrated_mm_h"], color="grey", ls=":")
    ax[0].set_xlabel("sewer sink q_s [mm/h]")
    ax[0].set_ylabel("street-level peak MAE [m]")
    ax[0].set_title("Calibration")
    ax[0].legend(fontsize=8)
    q = val["q_s_mm_h"]
    for ev, mk in zip(VAL_FLOOD + VAL_DRY + CAL, "osD^vPX*"):
        res = json.load(open(f"results/event_{tag(ev, q)}.json"))
        rs = rows(res)
        ax[1].scatter([r[1] for r in rs], [r[2] for r in rs], marker=mk, s=28, label=ev,
                      facecolors="none" if ev in CAL else None, edgecolors="k" if ev in CAL else None)
    lim = [0, 1.6]
    ax[1].plot(lim, lim, "k-", lw=0.8)
    ax[1].fill_between(lim, [l - 0.1 for l in lim], [l + 0.1 for l in lim], color="grey", alpha=0.2)
    ax[1].set_xlim(lim)
    ax[1].set_ylim(lim)
    ax[1].set_xlabel("observed peak depth [m]")
    ax[1].set_ylabel("model peak depth, street level [m]")
    ax[1].set_title(("Backwater, " if BW else "") + f"validation at q_s = {q:g} mm/h (open: calibration events); band +-0.10 m")
    ax[1].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(FIG, dpi=110)


if __name__ == "__main__":
    {"calibrate": calibrate, "validate": validate, "report": report}[sys.argv[1]]()
