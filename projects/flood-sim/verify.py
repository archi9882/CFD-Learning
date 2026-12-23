"""Verification gates 1 and 2a: core tests, analytic dam breaks, speed benchmark.

Gate 1 (core):     lake at rest with dry islands; mass budget in a closed and an open basin.
Gate 2a (analytic): Ritter (dry bed) and Stoker (wet bed) dam breaks, for order 1 and 2, SWASHES set-up:
                    L = 10 m, dam at x0 = 5 m, hL = 0.005 m, hR = 0 or 0.001 m, t = 6 s.
                    Flat frictionless bed. Grid study nx = 100 ... 3200.
                    Error: L1 norm of h, e = sum |h - h_exact| dx  [m^2].
                    Observed order p = log2(e(2dx) / e(dx)).
Speed:              cell updates per second on a 250 x 250 grid (the 5 km / 20 m size), both orders,
                    NumPy and Numba backends.
Gate 1 runs with the default order 2. test_core.py checks gate 1 for both orders.

Outputs: results/verification.json, figures/1_lake_at_rest.png, figures/2_rain_basin.png,
         figures/3_dambreak_profiles.png, figures/4_dambreak_convergence.png

Usage (from projects/flood-sim/):
    python verify.py
"""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import cases
import swe2d
from analytic import ritter, stoker

os.makedirs("results", exist_ok=True)
os.makedirs("figures", exist_ok=True)
BC_1D = {"west": "open", "east": "open", "south": "wall", "north": "wall"}
GRIDS = [100, 200, 400, 800, 1600, 3200]


def dambreak(nx, hR, order, t=6.0, L=10.0, x0=5.0, hL=0.005):
    dx = L / nx
    x = (np.arange(nx) + 0.5) * dx
    h0 = np.where(x < x0, hL, hR)[None, :]
    out = swe2d.run(h0, 0 * h0, 0 * h0, 0 * h0, dx, dx, t, BC_1D, order=order)
    exact = ritter(x, t, hL, x0)[0] if hR == 0 else stoker(x, t, hL, hR, x0)[0]
    return x, out, exact, dx * np.abs(out["h"][0] - exact).sum()


def core_summary(out, extra=()):
    s = {k: out[k] for k in ("steps", "volume_start", "volume_end", "mass_error")}
    s["volumes"] = {k: float(v) for k, v in out["volumes"].items()}
    ref = out["volumes"]["rain"] or out["volume_start"]
    s["relative_mass_error"] = abs(out["mass_error"]) / ref
    s["h_min"] = float(out["h"].min())
    for k in extra:
        s[k] = out[k]
    return {k: float(v) if isinstance(v, (np.floating, np.integer)) else v for k, v in s.items()}


res = {}

# ---- Gate 1 -------------------------------------------------------------
lake = cases.lake_at_rest()
basin = cases.rain_basin()
slope = cases.open_slope()
res["lake_at_rest"] = core_summary(lake, ("max_speed", "max_eta_change", "dry_fraction"))
res["rain_basin"] = core_summary(basin)
res["open_slope"] = core_summary(slope)
for k in ("lake_at_rest", "rain_basin", "open_slope"):
    print(k, json.dumps(res[k]))

fig, ax = plt.subplots(1, 2, figsize=(11, 4))
wet = lake["h"] > swe2d.H_DRY
im = ax[0].imshow(np.where(wet, lake["h"], np.nan), origin="lower", cmap="Blues")
ax[0].contour(lake["z"], levels=[0.5], colors="k", linewidths=0.8)
ax[0].set_title("Lake at rest after 600 s: depth [m]\n(black line: shore, white: dry islands)")
fig.colorbar(im, ax=ax[0])
speed = np.hypot(swe2d._velocity(lake["h"], lake["hu"]), swe2d._velocity(lake["h"], lake["hv"]))
im = ax[1].imshow(speed, origin="lower", cmap="magma")
ax[1].set_title(f"Speed [m/s], max = {res['lake_at_rest']['max_speed']:.1e}")
fig.colorbar(im, ax=ax[1])
fig.tight_layout()
fig.savefig("figures/1_lake_at_rest.png", dpi=120)
plt.close(fig)

fig, ax = plt.subplots(1, 2, figsize=(11, 4))
im = ax[0].imshow(basin["h_max"], origin="lower", cmap="Blues")
ax[0].contour(basin["z"], levels=12, colors="k", linewidths=0.4)
ax[0].set_title("Closed basin, 50 mm/h for 30 min:\npeak depth [m] (lines: bed contours)")
fig.colorbar(im, ax=ax[0])
ta = np.where(np.isfinite(basin["t_arrival"]), basin["t_arrival"] / 60, np.nan)
im = ax[1].imshow(ta, origin="lower", cmap="viridis")
ax[1].set_title("Arrival time of 5 cm depth [min]")
fig.colorbar(im, ax=ax[1])
fig.tight_layout()
fig.savefig("figures/2_rain_basin.png", dpi=120)
plt.close(fig)

# ---- Gate 2a -------------------------------------------------------------
fig, ax = plt.subplots(1, 2, figsize=(11, 4))
conv = {}
for j, (name, hR) in enumerate((("ritter", 0.0), ("stoker", 0.001))):
    conv[name] = {}
    for order in (1, 2):
        errs, clips, merrs = [], [], []
        for nx in GRIDS:
            x, out, exact, e = dambreak(nx, hR, order)
            errs.append(e)
            clips.append(out["volumes"]["clip"])
            merrs.append(out["mass_error"])
            if nx == 400:
                if order == 1:
                    ax[j].plot(x, exact, "k-", lw=1.5, label="exact")
                ax[j].plot(x, out["h"][0], f"C{order - 1}.", ms=2.5, label=f"order {order}, nx = 400")
        p = [float(np.log2(errs[i - 1] / errs[i])) for i in range(1, len(errs))]
        conv[name][f"order{order}"] = {"nx": GRIDS, "l1_error_m2": errs, "observed_order": p,
                                       "clip_volume_m2": clips, "mass_error_m2": merrs}
        print(name, f"order {order} L1:", ["%.3e" % e for e in errs], "p:", ["%.2f" % q for q in p])
    ax[j].set_title(f"{name.capitalize()} dam break, t = 6 s")
    ax[j].set_xlabel("x [m]")
    ax[j].set_ylabel("h [m]")
    ax[j].legend()
fig.tight_layout()
fig.savefig("figures/3_dambreak_profiles.png", dpi=120)
plt.close(fig)
res["dambreak"] = conv

fig, ax = plt.subplots(figsize=(5.5, 4))
dxs = 10.0 / np.array(GRIDS)
for name, mk in (("ritter", "o"), ("stoker", "s")):
    for order, ls in ((1, "--"), (2, "-")):
        ax.loglog(dxs, conv[name][f"order{order}"]["l1_error_m2"], mk + ls, label=f"{name}, order {order}")
e0 = conv["stoker"]["order1"]["l1_error_m2"][0]
ax.loglog(dxs, e0 * dxs / dxs[0], "k-", lw=0.6, label="slope 1")
ax.set_xlabel("dx [m]")
ax.set_ylabel("L1 error of h [m^2]")
ax.legend(fontsize=7)
ax.set_title("Grid convergence")
fig.tight_layout()
fig.savefig("figures/4_dambreak_convergence.png", dpi=120)
plt.close(fig)

# ---- Speed -----------------------------------------------------------------
z = np.zeros((250, 250))
h = 1.0 + 0.5 * np.exp(-((np.indices(z.shape) - 125) ** 2).sum(0) / 400.0)
res["speed"] = {"grid": [250, 250]}
backends = ["numpy"] + (["numba"] if swe2d._HAVE_NUMBA else [])
if swe2d._HAVE_NUMBA:      # compile first, so that the timing does not include the JIT step
    swe2d.run(h, 0 * h, 0 * h, z, 20.0, 20.0, 1e9, max_steps=2, n=0.03, backend="numba")
    import numba
    res["speed"]["numba_threads"] = numba.get_num_threads()
for backend in backends:
    for order in (1, 2):
        bench = swe2d.run(h, 0 * h, 0 * h, z, 20.0, 20.0, 1e9, max_steps=100, n=0.03, order=order,
                          backend=backend)
        tag = f"order{order}" if backend == "numpy" else f"numba_order{order}"
        res["speed"][f"{tag}_cell_updates_per_s"] = bench["cell_updates_per_s"]
        res["speed"][f"order{order}_cfl"] = 0.45 if order == 1 else 0.25
print("speed", res["speed"])

with open("results/verification.json", "w") as f:
    json.dump(res, f, indent=1)
print("wrote results/verification.json")
