"""Gate 2b-2: thin sheet flow from rain on a plane slope (the rain-on-grid case).

Set-up: 1D plane, length L, slope S, Manning n, uniform rain R, wall at the top (x=0),
open outlet at the bottom (x=L). Run until the flow is steady.

Steady state, exact for mass:        q(x) = R x
Kinematic wave (friction = gravity): h(x) = (n R x / sqrt(S))^(3/5)
The kinematic wave neglects inertia and the pressure gradient. Its error is small when
the kinematic number k = S L / (h_L Fr_L^2) is large (here k > 100, see the JSON output).

Why this test: in rain-on-grid models the film is thin (mm to cm) and the grid is
coarse (5-20 m). The dimensionless number S dx / h decides the error of hydrostatic
reconstruction. Here S dx / h is about 1 to 20, as in a real 20 m flood model.

Error: L1 norm of h over 0.2 L < x < 0.9 L, relative to the mean exact depth there.

Outputs: results/rain_slope.json, figures/7_rain_slope.png
Usage (from projects/flood-sim/):
    python verify_rain_slope.py            # swe2d only
    python verify_rain_slope.py --anuga    # also ANUGA (about 10 min)
"""
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import swe2d

os.makedirs("results", exist_ok=True)
os.makedirs("figures", exist_ok=True)
L, S, N, R_MM_H, T = 500.0, 0.005, 0.05, 50.0, 4 * 3600.0
R = R_MM_H * 1e-3 / 3600.0
GRIDS = [20.0, 10.0, 5.0, 2.5, 1.25]


def h_kinematic(x):
    return (N * R * x / np.sqrt(S)) ** 0.6


def error(x, h):
    m = (x > 0.2 * L) & (x < 0.9 * L)
    ex = h_kinematic(x[m])
    return float(np.abs(h[m] - ex).mean() / ex.mean())


def run_swe2d(dx, order):
    nx = int(round(L / dx))
    x = (np.arange(nx) + 0.5) * dx
    z = (S * (L - x))[None, :]
    h0 = np.zeros_like(z)
    bc = {"west": "wall", "east": "open", "south": "wall", "north": "wall"}
    out = swe2d.run(h0, h0, h0, z, dx, dx, T, bc=bc, n=N, rain=R, order=order)
    q_out = float(out["hu"][0, -1])
    return x, out["h"][0], q_out, out["wall_time_s"]


def run_anuga(dx):
    """ANUGA steady profile, cached in results/ (the .npz files are not committed)."""
    cache = f"results/anuga_slope_dx{dx:g}.npz"
    if os.path.exists(cache):
        d = np.load(cache)
        return d["x"], d["h"]
    x, h = _run_anuga(dx)
    np.savez(cache, x=x, h=h)
    return x, h


def _run_anuga(dx):
    import anuga
    m = int(round(L / dx))
    width = 4 * dx
    domain = anuga.rectangular_cross_domain(m, 4, len1=L, len2=width)
    domain.set_name(f"anuga_slope_dx{dx:g}")
    domain.set_datadir("/tmp")
    domain.set_store(False)
    domain.set_flow_algorithm("DE0")
    domain.set_quantity("elevation", lambda x, y: S * (L - x))
    domain.set_quantity("friction", N)
    domain.set_quantity("stage", expression="elevation")
    br = anuga.Reflective_boundary(domain)
    bo = anuga.Transmissive_boundary(domain)
    domain.set_boundary({"left": br, "right": bo, "top": br, "bottom": br})
    anuga.Rate_operator(domain, rate=R, factor=1.0)
    for _ in domain.evolve(yieldstep=T, finaltime=T):
        pass
    x = (np.arange(m) + 0.5) * dx
    pts = np.column_stack([x, np.full_like(x, width / 2)])
    stage = domain.get_quantity("stage").get_values(interpolation_points=pts)
    elev = domain.get_quantity("elevation").get_values(interpolation_points=pts)
    return x, np.maximum(stage - elev, 0.0)


if __name__ == "__main__":
    h_L = h_kinematic(L)
    u_L = R * L / h_L
    k = S * L / (h_L * u_L ** 2 / (swe2d.G * h_L))
    res = {"L": L, "S": S, "n": N, "rain_mm_h": R_MM_H, "t_end": T,
           "h_outlet_kinematic": h_L, "kinematic_number": k, "swe2d_order1": [], "swe2d_order2": [],
           "anuga": []}
    fig, ax = plt.subplots(1, 2, figsize=(11, 4))
    xf = np.linspace(0, L, 400)
    ax[0].plot(xf, h_kinematic(xf) * 1000, "k-", lw=2, label="kinematic wave (exact)")
    for order in (1, 2):
        for dx in GRIDS:
            x, h, q_out, wall = run_swe2d(dx, order)
            e = error(x, h)
            ratio = S * dx / h_kinematic(0.5 * L)
            res[f"swe2d_order{order}"].append({"dx": dx, "rel_l1_error": e, "S_dx_over_h_mid": ratio,
                                               "wall_s": wall})
            print(f"swe2d order {order} dx={dx:5.2f}  S*dx/h={ratio:5.2f}  rel L1 error={e:.3f}")
            if dx in (20.0, 5.0):
                ax[0].plot(x, h * 1000, "-" if order == 2 else ":", lw=1,
                           label=f"swe2d order {order}, dx = {dx:g} m")
    if "--anuga" in sys.argv:
        for dx in GRIDS[:4]:
            x, h = run_anuga(dx)
            e = error(x, h)
            res["anuga"].append({"dx": dx, "rel_l1_error": e})
            print(f"anuga dx={dx:5.2f}  rel L1 error={e:.3f}")
            if dx in (20.0, 5.0):
                ax[0].plot(x, h * 1000, "--", lw=1, label=f"ANUGA dx = {dx:g} m")
    ax[0].set_xlabel("x [m]")
    ax[0].set_ylabel("h [mm]")
    ax[0].set_title(f"Rain {R_MM_H:g} mm/h on slope {S}, n = {N}: steady depth")
    ax[0].legend(fontsize=7)
    for name, mk in (("swe2d_order1", "o:"), ("swe2d_order2", "o-"), ("anuga", "s--")):
        if res[name]:
            ax[1].loglog([r["dx"] for r in res[name]], [r["rel_l1_error"] for r in res[name]], mk, label=name)
    ax[1].set_xlabel("dx [m]")
    ax[1].set_ylabel("relative L1 error of h")
    ax[1].set_title("Error against kinematic wave")
    ax[1].legend()
    fig.tight_layout()
    fig.savefig("figures/7_rain_slope.png", dpi=120)
    with open("results/rain_slope.json", "w") as f:
        json.dump(res, f, indent=1)
    print("kinematic number", k, " wrote results/rain_slope.json")
