"""Make figures and a metrics table comparing PINN runs with the FD reference and Ghia (1982)."""
import numpy as np, json, os, glob
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from ghia import U_RE100, V_RE100
os.makedirs("figures", exist_ok=True)
plt.rcParams.update({"font.size": 10, "figure.dpi": 130})

def fd_ref(Re):
    f = {100: "results/fd_Re100_N129.npz", 1000: "results/fd_Re1000_N257.npz"}[Re]
    r = dict(np.load(f)); s = (r["N"] - 1)//128             # sample onto the 129x129 PINN grid
    return {k: r[k][::s, ::s] for k in ["u", "v", "psi"]} | {"x": r["x"][::s]}

# ---- Figure 1: FD grid convergence vs Ghia ----
fig, ax = plt.subplots(1, 2, figsize=(9, 4))
for N, ls in [(33, ":"), (65, "--"), (129, "-")]:
    r = np.load(f"results/fd_Re100_N{N}.npz"); m = N//2
    ax[0].plot(r["u"][:, m], r["x"], ls, label=f"FD {N}×{N}")
    ax[1].plot(r["x"], r["v"][m, :], ls, label=f"FD {N}×{N}")
ax[0].plot(U_RE100[:,1], U_RE100[:,0], "ko", mfc="none", label="Ghia 1982")
ax[1].plot(V_RE100[:,0], V_RE100[:,1], "ko", mfc="none", label="Ghia 1982")
ax[0].set(xlabel="u (x=0.5)", ylabel="y", title="Vertical centreline"); ax[1].set(xlabel="x", ylabel="v (y=0.5)", title="Horizontal centreline")
for a in ax: a.grid(alpha=.3); a.legend()
fig.suptitle("Step 1 — classical FD solver validated against Ghia, Re=100"); fig.tight_layout(); fig.savefig("figures/1_fd_validation.png")

psis = {N: np.load(f"results/fd_Re100_N{N}.npz")["psi"].min() for N in [33, 65, 129]}
p = np.log((psis[33]-psis[65])/(psis[65]-psis[129]))/np.log(2)
psi_ext = psis[129] + (psis[129]-psis[65])/(2**p - 1)
conv = dict(psi_min=psis, observed_order=p, richardson_psi_min=psi_ext, ghia_psi_min=-0.103423)

# ---- PINN metrics ----
rows = []
for f in sorted(glob.glob("results/pinn_re*.npz")):
    tag = os.path.basename(f)[5:-4]; P = dict(np.load(f)); meta = json.load(open(f[:-4] + ".json"))
    R = fd_ref(int(meta["Re"]))
    du, dv = P["u"] - R["u"], P["v"] - R["v"]
    rel = np.sqrt((du**2 + dv**2).sum() / (R["u"]**2 + R["v"]**2).sum())
    inner = (slice(4, -4), slice(4, -4))                     # exclude near-wall/corner band
    rel_in = np.sqrt((du[inner]**2 + dv[inner]**2).sum() / (R["u"][inner]**2 + R["v"][inner]**2).sum())
    res = P["res"]; div = res[2]
    rows.append(dict(tag=tag, Re=meta["Re"], bc_w=meta["bc_weight"], rel_L2=rel, rel_L2_interior=rel_in,
                     max_abs_err=float(np.abs(np.stack([du, dv])).max()),
                     mean_momentum_res=float(res[:2].mean()), mean_div=float(div.mean()),
                     final_loss=float(P["loss_train"][-1].sum()), wall_min=meta["wall_time_s"]/60))
    # ---- per-run figure: centrelines, error map, residual map ----
    x = P["x"]; m = len(x)//2
    fig, ax = plt.subplots(1, 4, figsize=(17, 4))
    ax[0].plot(R["u"][:, m], x, "k-", label="FD reference"); ax[0].plot(P["u"][:, m], x, "r--", label="PINN")
    ax[1].plot(x, R["v"][m, :], "k-", label="FD reference"); ax[1].plot(x, P["v"][m, :], "r--", label="PINN")
    if meta["Re"] == 100:
        ax[0].plot(U_RE100[:,1], U_RE100[:,0], "ko", mfc="none", ms=4, label="Ghia")
        ax[1].plot(V_RE100[:,0], V_RE100[:,1], "ko", mfc="none", ms=4, label="Ghia")
    ax[0].set(xlabel="u (x=0.5)", ylabel="y"); ax[1].set(xlabel="x", ylabel="v (y=0.5)")
    for a in ax[:2]: a.grid(alpha=.3); a.legend(fontsize=8)
    err = np.sqrt(du**2 + dv**2)
    im = ax[2].imshow(err, origin="lower", extent=[0,1,0,1], cmap="magma"); plt.colorbar(im, ax=ax[2]); ax[2].set_title("|velocity error| vs FD")
    im = ax[3].imshow(np.log10(res[:2].sum(0) + 1e-12), origin="lower", extent=[0,1,0,1], cmap="viridis"); plt.colorbar(im, ax=ax[3]); ax[3].set_title("log10 momentum residual")
    fig.suptitle(f"PINN Re={meta['Re']:.0f}, BC weight={meta['bc_weight']:g}  —  rel L2 error {rel:.1%}")
    fig.tight_layout(); fig.savefig(f"figures/2_pinn_{tag}.png"); plt.close(fig)
    # ---- streamlines ----
    fig, ax = plt.subplots(1, 2, figsize=(8, 4))
    for a, (U, V, t) in zip(ax, [(R["u"], R["v"], "FD reference"), (P["u"], P["v"], "PINN")]):
        a.streamplot(x, x, U, V, density=1.6, linewidth=.6, color=np.hypot(U, V), cmap="Blues"); a.set_aspect(1); a.set_title(t); a.set_xlim(0,1); a.set_ylim(0,1)
    fig.suptitle(f"Streamlines, Re={meta['Re']:.0f}"); fig.tight_layout(); fig.savefig(f"figures/3_stream_{tag}.png"); plt.close(fig)
    # ---- loss history ----
    fig, a = plt.subplots(figsize=(6, 3.5))
    L = P["loss_train"]; names = ["mom-x", "mom-y", "continuity", "lid u", "lid v", "wall u", "wall v", "p gauge"]
    for k in range(L.shape[1]): a.semilogy(P["loss_steps"], L[:, k] + 1e-16, label=names[k])
    a.axvline(json.load(open(f[:-4] + ".json"))["adam_iters"], color="gray", ls=":"); a.text(0.02, 0.03, "Adam | L-BFGS →", transform=a.transAxes)
    a.legend(fontsize=7, ncol=2); a.set(xlabel="iteration", ylabel="loss term", title=f"Loss history {tag}"); fig.tight_layout(); fig.savefig(f"figures/4_loss_{tag}.png"); plt.close(fig)

json.dump(dict(fd_convergence=conv, pinn=rows), open("results/metrics.json", "w"), indent=1, default=float)
print(json.dumps(conv, indent=1, default=float))
for r in rows: print({k: (round(v, 5) if isinstance(v, float) else v) for k, v in r.items()})
