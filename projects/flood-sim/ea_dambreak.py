"""Gate 2e: Environment Agency 2D benchmark tests 5, 6A and 6B (Neelz and Pender 2010).

Equations and solver: see swe2d.py (order 2, Numba backend when installed).

Test 5, dam break along a valley: real (smoothed) 10 m DEM, active area 19 km^2, model grid
    50 m, Manning n = 0.04, dry bed, inflow along a 269 m line at the valley head
    (0 -> 3000 m^3/s in 10 min, 10 min plateau, linear fall to 0 at 100 min), 30 h.
    The cells outside the active area polygon (or NODATA) get a high bed. They act as walls.
    Output: level and speed at 7 points every 60 s.
Test 6A, dam break with one building (laboratory scale, Soares-Frazao and Zech 2002):
    0.05 m DEM, model grid 0.1 m, n = 0.01, level 0.4 m for x < 0 and 0.02 m for x > 0,
    all walls, 120 s. Output: depth and speed at G1-G6 every 0.1 s.
Test 6B, the same at field scale: the EA document says "all dimensions x 20". Grid 2 m,
    n = 0.05, levels 8 m and 0.4 m, 30 min, output every 1 s.
    Note: the 6B DEM has the same bed values as 6A (only the cell size is x 20). The
    side slopes and the building edge cells are therefore not scaled.

Froude similarity check (not part of the EA test): a run on the 6A bed multiplied by 20,
    with n x 20^(1/6), dx x 20 and t x sqrt(20), must give h/20 at t/sqrt(20) identical to
    6A. Every term of the discrete equations scales the same way, so any difference shows a
    constant with hidden units in the code. Result: H_DRY (a fixed length) is the only one.

The published results exist only as graphs. The REF_* values are read by eye from the report
figures (full models; for 6A the UCL measurements). They are approximations, not data.

Outputs: results/ea_dambreak.json, figures/10_ea_test5.png, figures/11_ea_test6.png
Usage (from projects/flood-sim/):
    python ea_dambreak.py [test5] [test6a] [test6b] [similarity]
"""
import json
import os
import struct
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.path import Path

import swe2d
from ea_tests import DATA, block_mean, fetch, hydrograph, read_asc

# Test 5, read by eye from report Figure 8 series (full models only):
# point: (peak level range [m], arrival range [h], final level [m], bed before flood [m]).
# Point 5 is a pond: the "peak" is the final level after 30 h.
REF_TEST5 = {
    1: ((174.6, 175.1), (0.35, 0.45), 172.3, 171.3),
    2: ((165.9, 166.4), (0.65, 0.75), 162.7, 162.7),
    3: ((155.8, 156.2), (0.8, 0.9), 152.65, 150.7),
    4: ((152.1, 152.9), (1.35, 1.55), 150.3, 146.6),
    5: ((148.5, 149.0), (2.9, 3.3), 148.6, 144.5),
    6: ((173.6, 174.0), (0.45, 0.55), 172.3, 172.15),
    7: ((155.6, 155.95), (0.95, 1.05), 152.9, 152.75),
}
# Test 6A, UCL measurements read by eye (G6: full models): point -> {t [s]: depth [m]}.
REF_TEST6A = {
    "G1": {8: 0.11, 30: 0.05},
    "G2": {10: 0.035, 20: 0.10, 30: 0.09},
    "G3": {4: 0.12, 25: 0.06},
    "G4": {3: 0.12, 15: 0.09, 28: 0.075},
    "G5": {5: 0.10, 25: 0.06},
    "G6": {5: 0.35, 15: 0.27, 20: 0.21, 30: 0.163, 60: 0.088},   # full models (no clear UCL dots)
}
# Test 6B, full models read by eye: point -> {t [s]: depth [m]}.
REF_TEST6B = {
    "G3": {100: 2.2, 600: 1.3},
    "G4": {100: 2.15, 600: 1.3},
    "G5": {100: 2.0, 600: 1.3},
    "G6": {60: 5.5, 100: 4.3, 200: 2.6, 300: 1.85, 600: 1.3},   # times on the plateaus
}


def read_points(path):
    """Output points file: ID, X, Y (ID may be text)."""
    ids, xy = [], []
    with open(path) as f:
        next(f)
        for line in f:
            if line.strip():
                a, x, y = line.strip().split(",")[:3]
                ids.append(a.strip())
                xy.append((float(x), float(y)))
    return ids, np.array(xy)


def read_polygon(path):
    """First polygon of an ESRI shapefile (type 5, one part), as an (n, 2) array."""
    b = open(path, "rb").read()
    pos = 100 + 8
    npart, npt = struct.unpack("<2i", b[pos + 36:pos + 44])
    start = pos + 44 + 4 * npart
    return np.frombuffer(b[start:start + 16 * npt], dtype="<f8").reshape(-1, 2)


def cells_of(xy, x0, y0, dx):
    return (np.floor((xy[:, 1] - y0) / dx).astype(int), np.floor((xy[:, 0] - x0) / dx).astype(int))


def test5(dx=50.0):
    d = os.path.join(DATA, "Test5")
    zf, head = read_asc(os.path.join(d, "Test5DEM.asc"))
    f = int(round(dx / head["cellsize"]))
    nx, ny = zf.shape[1] // f, zf.shape[0] // f
    x0, y0 = head["xllcorner"], head["yllcorner"]
    z_wall = float(np.nanmax(zf)) + 100.0
    z = block_mean(zf, head, x0, y0, nx, ny, dx, z_wall=z_wall)
    poly = read_polygon(os.path.join(d, "Test5ActiveArea_region.shp"))
    xc, yc = np.meshgrid(x0 + dx * (np.arange(nx) + 0.5), y0 + dx * (np.arange(ny) + 0.5))
    inside = Path(poly).contains_points(np.stack([xc.ravel(), yc.ravel()], 1)).reshape(ny, nx)
    z[~inside] = z_wall
    active = z < z_wall
    Q = hydrograph(os.path.join(d, "Test5BC.csv"))
    a, b = np.array([232595.0, 830480.0]), np.array([232785.0, 830290.0])
    s = np.linspace(0.0, 1.0, 1000)[:, None]
    line = np.unique(np.stack(cells_of(a + s * (b - a), x0, y0, dx), axis=1), axis=0)
    cells = (line[:, 0], line[:, 1])
    if not active[cells].all():
        raise RuntimeError("inflow cell outside the active area")
    ids, xy = read_points(os.path.join(d, "Test5output.csv"))
    probes = cells_of(xy, x0, y0, dx)
    h0 = np.zeros_like(z)
    out = swe2d.run(h0, h0, h0, z, dx, dx, 30 * 3600.0, n=0.04,
                    inflow=lambda t: (cells, Q(t)), probes=probes, probe_dt=60.0)
    pr = out["probes"]
    zp = z[probes]
    res = {"dx": dx, "active_cells": int(active.sum()), "active_area_km2": float(active.sum() * dx * dx / 1e6),
           "inflow_cells": int(len(line)), "wall_s": out["wall_time_s"], "steps": out["steps"],
           "backend": out["backend"], "inflow_volume_m3": out["volumes"]["inflow"],
           "relative_mass_error": abs(out["mass_error"]) / out["volumes"]["inflow"],
           "halvings": out["volumes"]["halvings"], "points": {}}
    for k, pid in enumerate(ids):
        h = pr["h"][:, k]
        lvl = h + zp[k]
        wet = np.nonzero(h > 0.1)[0]
        res["points"][pid] = {
            "bed_m": float(zp[k]), "peak_level_m": float(lvl.max()),
            "t_peak_h": float(pr["t"][np.argmax(lvl)] / 3600), "final_level_m": float(lvl[-1]),
            "arrival_h_depth_gt_10cm": float(pr["t"][wet[0]] / 3600) if wet.size else None,
            "peak_speed_m_s": float(pr["speed"][:, k].max())}
    return res, pr, z, active, out["h_max"], zp


def test6_setup(which, scale=1.0):
    """Grid, bed, initial state and probes for 6A ('A') or 6B ('B').

    scale != 1 builds the Froude-similar copy of 6A: bed, levels and dx times scale.
    """
    d = os.path.join(DATA, "Test6")
    zf, head = read_asc(os.path.join(d, f"Test6{which}DEM.asc"))
    dx = {"A": 0.1, "B": 2.0}[which]
    nx, ny = zf.shape[1] // 2, zf.shape[0] // 2
    z = block_mean(zf, head, head["xllcorner"], head["yllcorner"], nx, ny, dx)
    up, down = {"A": (0.4, 0.02), "B": (8.0, 0.4)}[which]
    ids, xy = read_points(os.path.join(d, f"Test6{which}output.csv"))
    xc = head["xllcorner"] + dx * (np.arange(nx) + 0.5)
    probes = cells_of(xy, head["xllcorner"], head["yllcorner"], dx)
    z, dx, up, down = z * scale, dx * scale, up * scale, down * scale
    eta = np.where(xc[None, :] < 0.0 * scale, up, down) * np.ones_like(z)
    h0 = np.maximum(eta - z, 0.0)
    return z, h0, dx, ids, probes


def test6(which, scale=1.0, n=None, t_end=None, probe_dt=None):
    z, h0, dx, ids, probes = test6_setup(which, scale)
    n = n if n is not None else {"A": 0.01, "B": 0.05}[which]
    t_end = t_end if t_end is not None else {"A": 120.0, "B": 1800.0}[which]
    probe_dt = probe_dt if probe_dt is not None else {"A": 0.1, "B": 1.0}[which]
    zero = np.zeros_like(z)
    out = swe2d.run(h0, zero, zero, z, dx, dx, t_end, n=n, probes=probes, probe_dt=probe_dt)
    v0 = out["volume_start"]
    res = {"dx": dx, "n": n, "t_end_s": t_end, "cells": int(z.size), "wall_s": out["wall_time_s"],
           "steps": out["steps"], "backend": out["backend"],
           "relative_mass_error": abs(out["mass_error"]) / v0,
           "halvings": out["volumes"]["halvings"], "points": {}}
    pr = out["probes"]
    for k, pid in enumerate(ids):
        res["points"][pid] = {"peak_depth_m": float(pr["h"][:, k].max()),
                              "peak_speed_m_s": float(pr["speed"][:, k].max())}
    return res, pr, ids


def similarity(s=20.0, t_end=5.0):
    """Run 6A and its x20 Froude-similar copy (NumPy backend, so H_DRY can change).

    Compare the depth fields at the same scaled time. Run 1 keeps H_DRY = 1e-6 m in both
    runs. Run 2 also scales H_DRY by s. H_DRY is a length, so only run 2 is exactly similar.
    """
    za, ha, dxa, _, _ = test6_setup("A")
    zs, hs, dxs, _, _ = test6_setup("A", scale=s)
    zero = np.zeros_like(za)
    a = swe2d.run(ha, zero, zero, za, dxa, dxa, t_end, n=0.01, backend="numpy")
    out = {"scale": s, "t_end_6a_s": t_end, "steps_6a": a["steps"]}
    h_dry = swe2d.H_DRY
    for tag, f in (("h_dry_fixed", 1.0), ("h_dry_scaled", s)):
        swe2d.H_DRY = h_dry * f
        try:
            b = swe2d.run(hs, zero, zero, zs, dxs, dxs, t_end * s ** 0.5, n=0.01 * s ** (1 / 6),
                          backend="numpy")
        finally:
            swe2d.H_DRY = h_dry
        diff = float(np.max(np.abs(b["h"] / s - a["h"])))
        out[tag] = {"steps": b["steps"], "max_abs_depth_diff_m_at_6a_scale": diff}
        print(f"Froude similarity x{s:g}, t = {t_end:g} s, {tag}: steps {a['steps']} vs {b['steps']}, "
              f"max |h/{s:g} - h_6A| = {diff:.2e} m")
    return out


def at(pr, k, t):
    return float(np.interp(t, pr["t"], pr["h"][:, k]))


def main(which):
    fetch()
    res = {}
    if "test5" in which:
        r, pr, z, active, hmax, zp = test5()
        res["test5"] = {"reference_read_by_eye": {str(k): {"peak_level_range_m": v[0], "arrival_range_h": v[1],
                                                           "final_level_m": v[2], "bed_m": v[3]}
                                                  for k, v in REF_TEST5.items()}, "run": r}
        print(f"test5 dx={r['dx']:g}: {r['active_cells']} active cells ({r['active_area_km2']:.2f} km2), "
              f"wall {r['wall_s']:.0f} s, {r['steps']} steps, mass err {r['relative_mass_error']:.1e}, "
              f"halvings {r['halvings']}")
        for pid, p in r["points"].items():
            ref = REF_TEST5[int(pid)]
            print(f"   point {pid}: bed {p['bed_m']:.2f} (ref ~{ref[3]})  peak {p['peak_level_m']:.2f} "
                  f"(ref {ref[0]})  arrival {p['arrival_h_depth_gt_10cm']} h (ref {ref[1]})  "
                  f"final {p['final_level_m']:.2f} (ref ~{ref[2]})  peak speed {p['peak_speed_m_s']:.2f}")
        fig, ax = plt.subplots(1, 3, figsize=(16, 4.8))
        im = ax[0].imshow(np.where(active, np.where(hmax > 0.01, hmax, np.nan), np.nan),
                          origin="lower", cmap="Blues")
        ax[0].contour(np.where(active, z, np.nan), levels=15, colors="k", linewidths=0.3)
        ax[0].set_title("EA Test 5: peak depth [m], 50 m grid")
        fig.colorbar(im, ax=ax[0])
        for k in range(7):
            lvl = pr["h"][:, k] + zp[k]
            ax[1].plot(pr["t"] / 3600, lvl, color=f"C{k}", label=f"point {k + 1}")
            lo, hi = REF_TEST5[k + 1][0]
            ax[1].plot([0.2, 0.2], [lo, hi], color=f"C{k}", lw=4)
            ax[2].plot(pr["t"] / 3600, pr["speed"][:, k], color=f"C{k}")
        ax[1].set_xscale("log")
        ax[1].set_xlim(0.1, 30)
        ax[1].set_xlabel("t [h] (log)")
        ax[1].set_ylabel("level [m] (bar at 0.2 h = report peak range)")
        ax[1].legend(fontsize=7)
        ax[2].set_xlim(0, 8)
        ax[2].set_xlabel("t [h]")
        ax[2].set_title("speed [m/s]")
        fig.tight_layout()
        fig.savefig("figures/10_ea_test5.png", dpi=120)
        plt.close(fig)
    runs6 = {}
    for key, w in (("test6a", "A"), ("test6b", "B")):
        if key in which:
            r, pr, ids = test6(w)
            ref = REF_TEST6A if w == "A" else REF_TEST6B
            r["compare"] = {pid: {str(t): {"model": at(pr, ids.index(pid), t), "ref": v} for t, v in d.items()}
                            for pid, d in ref.items()}
            res[key] = r
            runs6[w] = (pr, ids)
            print(f"{key}: {r['cells']} cells, wall {r['wall_s']:.0f} s, {r['steps']} steps, "
                  f"mass err {r['relative_mass_error']:.1e}, halvings {r['halvings']}")
            for pid, c in r["compare"].items():
                print("   " + pid + ": " + ", ".join(f"t={t}: {v['model']:.3f} (ref ~{v['ref']})" for t, v in c.items()))
    if runs6:
        fig, ax = plt.subplots(1, len(runs6), figsize=(6.5 * len(runs6), 4.5), squeeze=False)
        for j, (w, (pr, ids)) in enumerate(runs6.items()):
            ref = REF_TEST6A if w == "A" else REF_TEST6B
            for k, pid in enumerate(ids):
                ax[0, j].plot(pr["t"], pr["h"][:, k], color=f"C{k}", lw=1, label=pid)
                for t, v in ref.get(pid, {}).items():
                    ax[0, j].plot([t], [v], "x", color=f"C{k}")
            ax[0, j].set_title(f"EA Test 6{w}: depth (x = report, read by eye)")
            ax[0, j].set_xlabel("t [s]")
            ax[0, j].set_ylabel("h [m]")
            ax[0, j].set_xlim(0, 60 if w == "A" else 600)
            ax[0, j].legend(fontsize=7)
        fig.tight_layout()
        fig.savefig("figures/11_ea_test6.png", dpi=120)
        plt.close(fig)
    if "similarity" in which:
        res["froude_similarity"] = similarity()
    path = "results/ea_dambreak.json"
    old = json.load(open(path)) if os.path.exists(path) else {}
    old.update(res)
    with open(path, "w") as f:
        json.dump(old, f, indent=1)
    print("wrote", path)


if __name__ == "__main__":
    main(sys.argv[1:] or ["test5", "test6a", "test6b", "similarity"])
