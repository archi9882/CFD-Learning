"""Gate 2c: cross-check against ANUGA on the rain-basin case.

Both solvers solve the same 2D shallow water equations (see swe2d.py):
closed basin 1280 m x 960 m, dry at t=0, rain 50 mm/h for 30 min, Manning n = 0.05,
reflective walls, bed z(x, y) from cases.basin_bed_fn().

    swe2d: finite volume on Cartesian cells, HLL + hydrostatic reconstruction, order 2 (default).
    ANUGA: second-order finite volume on triangles (flow algorithm DE0), rain by Rate_operator.

There is no exact solution. The test: the difference between the two must shrink
when both grids are refined. If it does not shrink, at least one solver has an error.

Comparison points: the cell centres of the 20 m grid (64 x 48 points).
swe2d on finer grids is interpolated to those points (mean of the 2 x 2 cells at the point).
ANUGA is interpolated to the same points.

Outputs: results/anuga_check.json, figures/6_anuga_check.png
Usage (from projects/flood-sim/):
    python anuga_check.py
"""
import json
import os
import time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import cases

os.makedirs("results", exist_ok=True)
os.makedirs("figures", exist_ok=True)
L = (1280.0, 960.0)
T_OUT = [600.0, 1200.0, 1800.0, 3600.0]
N_MANNING, RAIN = 0.05, 50.0 * cases.MM_PER_H
DX_COARSE = 20.0


def compare_points():
    x = (np.arange(int(L[0] / DX_COARSE)) + 0.5) * DX_COARSE
    y = (np.arange(int(L[1] / DX_COARSE)) + 0.5) * DX_COARSE
    return np.meshgrid(x, y)


def to_coarse(h, dx):
    """Value at each 20 m cell centre: mean of the fine cells that touch the point."""
    f = int(round(DX_COARSE / dx))
    if f == 1:
        return h
    a = f // 2 - 1                              # the point is the corner of cells a and a+1
    blocks = h.reshape(h.shape[0] // f, f, h.shape[1] // f, f)
    return blocks[:, a:a + 2, :, a:a + 2].mean(axis=(1, 3))


def run_swe2d(dx):
    import swe2d
    nx, ny = int(round(L[0] / dx)), int(round(L[1] / dx))
    X, Y = np.meshgrid((np.arange(nx) + 0.5) * dx, (np.arange(ny) + 0.5) * dx)
    z = cases.basin_bed_fn(*L)(X, Y)
    h = np.zeros_like(z)
    hu = hv = np.zeros_like(z)
    rain = lambda t: RAIN if t < 1800.0 else 0.0
    snaps, t0, wall, vol = {}, 0.0, 0.0, {}
    for t in T_OUT:
        out = swe2d.run(h, hu, hv, z, dx, dx, t - t0, n=N_MANNING, rain=lambda s, t0=t0: rain(s + t0))
        h, hu, hv, t0 = out["h"], out["hu"], out["hv"], t
        wall += out["wall_time_s"]
        snaps[t] = to_coarse(h, dx)
        vol[t] = float(h.sum() * dx * dx)
    return snaps, vol, wall


def run_anuga(dx):
    """ANUGA run, cached in results/ (the .npz files are not committed)."""
    cache = f"results/anuga_basin_dx{dx:g}.npz"
    if os.path.exists(cache):
        d = np.load(cache)
        snaps = {t: d[f"h{t:g}"] for t in T_OUT}
        vol = {t: float(d[f"v{t:g}"]) for t in T_OUT}
        return snaps, vol, float(d["wall"])
    snaps, vol, wall = _run_anuga(dx)
    np.savez(cache, wall=wall, **{f"h{t:g}": snaps[t] for t in T_OUT}, **{f"v{t:g}": vol[t] for t in T_OUT})
    return snaps, vol, wall


def _run_anuga(dx):
    import anuga
    m, n = int(round(L[0] / dx)), int(round(L[1] / dx))
    domain = anuga.rectangular_cross_domain(m, n, len1=L[0], len2=L[1])
    domain.set_name(f"anuga_basin_dx{dx:g}")
    domain.set_datadir("/tmp")
    domain.set_store(False)
    domain.set_flow_algorithm("DE0")
    domain.set_quantity("elevation", lambda x, y: cases.basin_bed_fn(*L)(x, y), location="centroids")
    domain.set_quantity("friction", N_MANNING, location="centroids")
    domain.set_quantity("stage", expression="elevation", location="centroids")
    br = anuga.Reflective_boundary(domain)
    domain.set_boundary({"left": br, "right": br, "top": br, "bottom": br})
    anuga.Rate_operator(domain, rate=lambda t: RAIN if t < 1800.0 else 0.0, factor=1.0)
    X, Y = compare_points()
    pts = np.column_stack([X.ravel(), Y.ravel()])
    snaps, vol, wall0 = {}, {}, time.perf_counter()
    for t in domain.evolve(yieldstep=600.0, finaltime=T_OUT[-1]):
        t = float(round(t))
        if t in T_OUT:
            stage = domain.get_quantity("stage").get_values(interpolation_points=pts)
            elev = domain.get_quantity("elevation").get_values(interpolation_points=pts)
            snaps[t] = np.maximum(stage - elev, 0.0).reshape(X.shape)
            vol[t] = float(domain.get_water_volume())
    return snaps, vol, time.perf_counter() - wall0


def metrics(a, b):
    d = a - b
    wa, wb = a > 0.05, b > 0.05
    hits = (wa & wb).sum()
    csi = hits / max(1, (wa | wb).sum())
    return {"rms_m": float(np.sqrt((d ** 2).mean())), "max_abs_m": float(np.abs(d).max()),
            "csi_5cm": float(csi)}


if __name__ == "__main__":
    grids = [20.0, 10.0, 5.0]
    res = {"grids_m": grids, "t_out_s": T_OUT, "rain_volume_m3": RAIN * 1800.0 * L[0] * L[1],
           "runs": {}}
    sw, an = {}, {}
    for dx in grids:
        sw[dx] = run_swe2d(dx)
        an[dx] = run_anuga(dx)
        row = {"swe2d_wall_s": sw[dx][2], "anuga_wall_s": an[dx][2],
               "swe2d_volume_m3": sw[dx][1], "anuga_volume_m3": an[dx][1],
               "difference": {str(t): metrics(sw[dx][0][t], an[dx][0][t]) for t in T_OUT},
               "swe2d_vs_finest_swe2d": {}, "anuga_vs_finest_anuga": {}}
        res["runs"][str(dx)] = row
        print(f"dx={dx:g}  swe2d {sw[dx][2]:.1f} s, anuga {an[dx][2]:.1f} s")
        for t in T_OUT:
            print(f"   t={t:6.0f}  {row['difference'][str(t)]}  V_swe2d={sw[dx][1][t]:.2f}  V_anuga={an[dx][1][t]:.2f}")
    # Self-convergence of each solver against its own finest grid.
    fine = grids[-1]
    for dx in grids[:-1]:
        for t in T_OUT:
            res["runs"][str(dx)]["swe2d_vs_finest_swe2d"][str(t)] = metrics(sw[dx][0][t], sw[fine][0][t])
            res["runs"][str(dx)]["anuga_vs_finest_anuga"][str(t)] = metrics(an[dx][0][t], an[fine][0][t])
    with open("results/anuga_check.json", "w") as f:
        json.dump(res, f, indent=1)

    fig, ax = plt.subplots(2, 3, figsize=(14, 7))
    t = 1200.0
    vmax = max(sw[fine][0][t].max(), an[fine][0][t].max())
    for j, dx in enumerate(grids):
        d = sw[dx][0][t] - an[dx][0][t]
        im = ax[1, j].imshow(d, origin="lower", cmap="RdBu_r", vmin=-0.1, vmax=0.1,
                             extent=[0, L[0], 0, L[1]])
        ax[1, j].set_title(f"swe2d - ANUGA at t = {t:.0f} s, dx = {dx:g} m [m]")
    fig.colorbar(im, ax=ax[1, :].tolist(), shrink=0.8)
    for j, (name, s) in enumerate((("swe2d", sw), ("ANUGA", an))):
        im = ax[0, j].imshow(s[fine][0][t], origin="lower", cmap="Blues", vmin=0, vmax=vmax,
                             extent=[0, L[0], 0, L[1]])
        ax[0, j].set_title(f"{name}, dx = {fine:g} m: depth at t = {t:.0f} s [m]")
    fig.colorbar(im, ax=ax[0, :2].tolist(), shrink=0.8)
    rms = [[res["runs"][str(dx)]["difference"][str(tt)]["rms_m"] for dx in grids] for tt in T_OUT]
    for tt, r in zip(T_OUT, rms):
        ax[0, 2].loglog(grids, r, "o-", label=f"t = {tt:.0f} s")
    ax[0, 2].set_xlabel("dx [m]")
    ax[0, 2].set_ylabel("RMS depth difference [m]")
    ax[0, 2].set_title("swe2d vs ANUGA")
    ax[0, 2].legend(fontsize=8)
    fig.savefig("figures/6_anuga_check.png", dpi=110, bbox_inches="tight")
    print("wrote results/anuga_check.json")
