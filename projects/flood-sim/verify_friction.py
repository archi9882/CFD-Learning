"""Gate 2b: verify Manning friction against two exact solutions.

A. Friction decay. Flat bed, uniform depth h and velocity u0, no gradients.
   The momentum equation becomes  du/dt = -g n^2 u^2 / h^(4/3).
   Exact solution:                u(t) = u0 / (1 + g n^2 u0 t / h^(4/3)).
   The semi-implicit update u_new = u / (1 + dt g n^2 u / h^(4/3)) gives
   1/u_new = 1/u + dt g n^2 / h^(4/3). That is the exact solution, for any dt.
   Test: the error must be at round-off level for every dt.

B. Normal depth. Steady uniform flow on a plane with slope S, unit discharge q.
   Gravity balances friction:     g h S = g n^2 q^2 / h^(7/3)
   Exact normal depth:            h_n = (n q / sqrt(S))^(3/5).
   Discrete steady state of this scheme. Each face sees a bed step dz = S dx, so the
   reconstructed depths are h (upstream side) and h - dz (downstream side). Two effects:
     1. The slope force is g S (h - dz/2), not g S h.
     2. The HLL mass flux has a diffusion term sL sR (h*R - h*L)/(sR - sL) > 0.
        So the face mass flux q is larger than the cell discharge qc = hu.
   Unknowns h, qc. Equations:  g n^2 qc^2 / h^(7/3) = g S (h - dz/2)   and   F_HLL(h, qc) = q.
   Both effects are first order in dx and vanish as dx -> 0.
   This prediction is for order 1. Order 2 reconstructs eta and h linearly, so on a
   uniform slope both face sides see the same bed and both effects vanish. Order 2 must
   then give h_n up to round-off on every grid.
   Start: h = h_n, hu = q. The flow relaxes to the discrete steady state by
   diffusion, time scale about L^2 / (q / 2S) = 50,000 s, so we run 40,000 s.
   Test: grid study. Error against h_n must fall at order 1.
   The error against the discrete prediction must be much smaller.

Outputs: results/friction.json, figures/5_friction.png
Usage (from projects/flood-sim/):
    python verify_friction.py
"""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.optimize import fsolve

import swe2d

G = swe2d.G
os.makedirs("results", exist_ok=True)
os.makedirs("figures", exist_ok=True)
OPEN = {s: "open" for s in swe2d.SIDES}


def discrete_steady(S, n, q, dx):
    """Steady uniform state of the discrete scheme: returns (h, cell discharge qc)."""
    dz = S * dx

    def eqs(v):
        h, qc = v
        u = qc / h
        hL, hR = h, h - dz                       # reconstructed depths at a face
        sL = min(u - np.sqrt(G * hL), u - np.sqrt(G * hR))
        sR = max(u + np.sqrt(G * hL), u + np.sqrt(G * hR))
        F = (sR * hL * u - sL * hR * u + sL * sR * (hR - hL)) / (sR - sL)
        return [n ** 2 * qc ** 2 / h ** (7 / 3) - S * (h - dz / 2), F - q]

    h, qc = fsolve(eqs, [(n * q / np.sqrt(S)) ** 0.6, q], xtol=1e-14)
    return float(h), float(qc)


def main():
    res = {}
    # ---- A. friction decay -------------------------------------------------------
    h0, u0, n, T = 1.0, 2.0, 0.03, 600.0
    u_exact = u0 / (1 + G * n ** 2 * u0 * T / h0 ** (4 / 3))
    dts = [60.0, 30.0, 15.0, 7.5, 3.75, 1.875]
    errs = []
    for dt in dts:
        h = np.full((4, 4), h0)
        out = swe2d.run(h, h * u0, 0 * h, 0 * h, 1e5, 1e5, T, bc=OPEN, n=n, dt_max=dt, order=1)
        u = out["hu"][0, 0] / out["h"][0, 0]
        errs.append(abs(u - u_exact) / u_exact)
    res["decay"] = {"h": h0, "u0": u0, "n": n, "t": T, "u_exact": u_exact,
                    "dt": dts, "relative_error": errs}
    print("decay  rel err:", ["%.3e" % e for e in errs])

    # ---- B. normal depth on a slope -----------------------------------------------
    S, n, q, L, T = 1e-3, 0.03, 1.0, 5000.0, 40000.0
    h_n = (n * q / np.sqrt(S)) ** 0.6
    dxs = [50.0, 25.0, 12.5, 6.25]
    rows = []
    profiles = {}
    for dx in dxs:
        nx = int(L / dx)
        x = (np.arange(nx) + 0.5) * dx
        z = (S * (L - x))[None, :]
        h = np.full_like(z, h_n)
        bc = {"west": "wall", "east": "open", "south": "wall", "north": "wall"}
        inflow = lambda t, dx=dx: ((np.array([0]), np.array([0])), q * dx)   # q [m^2/s] x width dy = dx
        out = swe2d.run(h, q + 0 * h, 0 * h, z, dx, dx, T, bc=bc, n=n, inflow=inflow, order=1)
        out2 = swe2d.run(h, q + 0 * h, 0 * h, z, dx, dx, T, bc=bc, n=n, inflow=inflow, order=2)
        mid = (x > L / 3) & (x < 2 * L / 3)
        h_mid = float(out["h"][0, mid].mean())
        q_mid = float(out["hu"][0, mid].mean())
        spread = float(np.ptp(out["h"][0, mid]))
        h_disc, qc_disc = discrete_steady(S, n, q, dx)
        rows.append({"dx": dx, "h_mid": h_mid, "q_mid": q_mid, "h_spread_mid": spread,
                     "h_discrete_prediction": h_disc, "qc_discrete_prediction": qc_disc,
                     "rel_error_q_cell_vs_q": abs(q_mid - q) / q,
                     "rel_error_vs_hn": abs(h_mid - h_n) / h_n,
                     "rel_error_vs_discrete": abs(h_mid - h_disc) / h_disc,
                     "order2_h_mid": float(out2["h"][0, mid].mean()),
                     "order2_rel_error_vs_hn": float(np.abs(out2["h"][0, mid] - h_n).max() / h_n),
                     "relative_mass_error": abs(out["mass_error"]) / out["volumes"]["inflow"]})
        profiles[dx] = (x, out["h"][0])
        print("   order 2: max rel error vs h_n in middle third = %.2e" % rows[-1]["order2_rel_error_vs_hn"])
        print("normal dx=%5.2f h_mid=%.6f h_disc=%.6f h_n=%.6f | qc_mid=%.6f qc_disc=%.6f | spread=%.1e" %
              (dx, h_mid, h_disc, h_n, q_mid, qc_disc, spread))
    eB = [r["rel_error_vs_hn"] for r in rows]
    pB = [float(np.log2(eB[i - 1] / eB[i])) for i in range(1, len(eB))]
    res["normal_depth"] = {"S": S, "n": n, "q": q, "L": L, "t": T, "h_n": h_n,
                           "grids": rows, "observed_order_vs_hn": pB}
    print("normal rel err vs h_n:", ["%.3e" % e for e in eB], "p:", ["%.2f" % p for p in pB])

    # ---- figure ---------------------------------------------------------------------
    fig, ax = plt.subplots(1, 2, figsize=(11, 4))
    ax[0].semilogx(dts, np.maximum(errs, 1e-17), "o-", label="solver")
    ax[0].axhline(2.2e-16, color="k", ls=":", lw=0.8, label="machine epsilon")
    ax[0].set_yscale("log")
    ax[0].set_ylim(1e-17, 1e-12)
    ax[0].set_xlabel("dt [s]")
    ax[0].set_ylabel("relative error of u at t = 600 s")
    ax[0].set_title("A. Friction decay: exact for every dt")
    ax[0].legend()
    for dx in dxs:
        x, hh = profiles[dx]
        ax[1].plot(x, hh, lw=1, label=f"dx = {dx} m")
    ax[1].axhline(h_n, color="k", ls="--", lw=0.8, label=f"h_n = {h_n:.4f} m")
    ax[1].set_ylim(h_n - 0.03, h_n + 0.03)
    ax[1].set_xlabel("x [m]")
    ax[1].set_ylabel("h [m]")
    ax[1].set_title(f"B. Uniform flow, S = {S}, n = {n}, q = {q} m^2/s, t = {T:.0f} s")
    ax[1].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig("figures/5_friction.png", dpi=120)
    plt.close(fig)

    with open("results/friction.json", "w") as f:
        json.dump(res, f, indent=1)
    print("wrote results/friction.json")


if __name__ == "__main__":
    main()
