"""Gate 2d: Environment Agency 2D benchmark tests 2 and 4 (Neelz and Pender 2010, SC080035).

Equations and solver: see swe2d.py (order 2). Inflow: mass source with zero momentum in
the cells under the inflow line. All other boundaries are closed (walls).

Test 2, filling of floodplain depressions: 2000 m x 2000 m, 4 x 4 depressions about 0.5 m
    deep, dry bed, inflow along 100 m of the west side from the north-west corner,
    peak 20 m^3/s, Manning n = 0.03, 20 m grid, 48 h. Output: level at 16 depression
    centres every 300 s, final volume.
Test 4, flood propagation over a flat floodplain: 1000 m x 2000 m, bed z = 0, dry bed,
    inflow along 20 m in the middle of the west side, peak 20 m^3/s, n = 0.05, 5 h.
    The specified grid is 5 m. We run 20 m, 10 m and 5 m.
    Output: depth and speed at 6 points every 20 s.

The published results exist only as graphs. The reference values in REF_TEST4 are read by
eye from the report figures (full models only, about +-0.01 m and +-3 min). They are
approximations, not data.

Input data: Open Government Licence v3.0, Environment Agency. Downloaded to data/ (not
committed) and checked against the SHA-256 that ANUGA's validation suite also uses.

Outputs: results/ea_tests.json, figures/8_ea_test4.png, figures/9_ea_test2.png
Usage (from projects/flood-sim/):
    python ea_tests.py [test2] [test4] [test2study]
"""
import hashlib
import io
import json
import os
import sys
import urllib.request
import zipfile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import swe2d

URL = "https://assets.publishing.service.gov.uk/media/6033a9bbd3bf7f72182e99ca/Benchmarking_Model_Data.zip"
SHA256 = "388c2789570e5975fe909033e34bedbe5d7bde5e6d7f9b7d7c1eaf04e58bc732"
DATA = "data"
os.makedirs("results", exist_ok=True)
os.makedirs("figures", exist_ok=True)

# Read by eye from report Figures (Test 4, points 1-6): peak depth [m], arrival [min].
REF_TEST4 = {1: (0.32, 8), 2: (0.28, 15), 3: (0.23, 27), 4: (0.20, 43), 5: (0.18, 58), 6: (0.175, 62)}


def fetch():
    """Download and unpack the EA data set once. Refuse a file with a wrong checksum."""
    if all(os.path.isdir(os.path.join(DATA, t)) for t in ("Test2", "Test4", "Test5", "Test6")):
        return
    os.makedirs(DATA, exist_ok=True)
    raw = urllib.request.urlopen(URL).read()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise RuntimeError("Checksum mismatch for the EA data set")
    outer = zipfile.ZipFile(io.BytesIO(raw))
    for name in outer.namelist():
        if name.startswith("Test") and name.endswith(".zip"):
            dest = os.path.join(DATA, name.split("_")[0])
            os.makedirs(dest, exist_ok=True)
            with zipfile.ZipFile(io.BytesIO(outer.read(name))) as inner:
                for info in inner.infolist():
                    if not info.is_dir():
                        with open(os.path.join(dest, os.path.basename(info.filename)), "wb") as f:
                            f.write(inner.read(info))


def read_csv(path):
    return np.loadtxt(path, delimiter=",", skiprows=1)


def hydrograph(path):
    """Inflow table (minutes, m^3/s) -> function Q(t [s]) with linear interpolation."""
    tab = read_csv(path)
    tq, qq = tab[:, 0] * 60.0, tab[:, 1]
    return lambda t: float(np.interp(t, tq, qq, right=0.0))


def read_asc(path):
    with open(path) as f:
        head = {}
        for _ in range(6):
            k, v = f.readline().split()
            head[k.lower()] = float(v)
        z = np.loadtxt(f)
    z[z == head["nodata_value"]] = np.nan
    return z[::-1], head          # row 0 = south


def block_mean(z, head, x0, y0, nx, ny, dx, sample="mean", z_wall=None):
    """Bed of each model cell (origin x0, y0) from a finer DEM.

    sample="mean": mean of the fine cells inside the model cell.
    sample="point": the fine cell at the model cell centre (upper-right of the centre).
    NODATA: a model cell with less than half valid fine cells gets z_wall (a high bed that
    acts as a wall). Other model cells use the mean of their valid fine cells.
    """
    c = head["cellsize"]
    f = int(round(dx / c))
    i0 = int(round((x0 - head["xllcorner"]) / c))
    j0 = int(round((y0 - head["yllcorner"]) / c))
    sub = z[j0:j0 + ny * f, i0:i0 + nx * f].reshape(ny, f, nx, f)
    if sample == "point":
        return sub[:, f // 2, :, f // 2].copy()
    valid = np.isfinite(sub).mean(axis=(1, 3))
    with np.errstate(invalid="ignore"):
        out = np.nanmean(np.where(np.isfinite(sub), sub, np.nan), axis=(1, 3))
    if z_wall is not None:
        out[~(valid >= 0.5)] = z_wall
    return out


def cell_index(px, py, dx):
    return (np.floor(np.asarray(py) / dx).astype(int), np.floor(np.asarray(px) / dx).astype(int))


def test4(dx):
    Q = hydrograph(os.path.join(DATA, "Test4", "Test4BC.csv"))
    pts = read_csv(os.path.join(DATA, "Test4", "Test4output.csv"))
    nx, ny = int(1000 / dx), int(2000 / dx)
    z = np.zeros((ny, nx))
    rows = np.arange(int(990 / dx), int(np.ceil(1010 / dx)))          # 20 m line, x in [0, dx]
    cells = (rows, np.zeros_like(rows))
    probes = cell_index(pts[:, 1], pts[:, 2], dx)
    out = swe2d.run(z, z, z, z, dx, dx, 5 * 3600.0, n=0.05, inflow=lambda t: (cells, Q(t)),
                    probes=probes, probe_dt=20.0)
    pr = out["probes"]
    res = {"dx": dx, "wall_s": out["wall_time_s"], "steps": out["steps"],
           "relative_mass_error": abs(out["mass_error"]) / out["volumes"]["inflow"],
           "halvings": out["volumes"]["halvings"], "points": {}}
    for k in range(len(pts)):
        h = pr["h"][:, k]
        wet = np.nonzero(h > 0.01)[0]
        res["points"][int(pts[k, 0])] = {
            "peak_depth_m": float(h.max()),
            "arrival_min_h_gt_1cm": float(pr["t"][wet[0]] / 60) if wet.size else None,
            "peak_speed_m_s": float(pr["speed"][:, k].max())}
    return res, pr


def test2(dx=20.0, sample="mean"):
    z2, head = read_asc(os.path.join(DATA, "Test2", "test2DEM.asc"))
    Q = hydrograph(os.path.join(DATA, "Test2", "Test2_BC.csv"))
    pts = read_csv(os.path.join(DATA, "Test2", "Test2output.csv"))
    n = int(2000 / dx)
    z = block_mean(z2, head, 0.0, 0.0, n, n, dx, sample)
    rows = np.arange(int(1900 / dx), n)                              # 100 m south from the NW corner
    cells = (rows, np.zeros_like(rows))
    probes = cell_index(pts[:, 1], pts[:, 2], dx)
    h0 = np.zeros_like(z)
    out = swe2d.run(h0, h0, h0, z, dx, dx, 48 * 3600.0, n=0.03, inflow=lambda t: (cells, Q(t)),
                    probes=probes, probe_dt=300.0)
    pr = out["probes"]
    zp = z[probes]
    res = {"dx": dx, "bed_sampling": sample, "wall_s": out["wall_time_s"], "steps": out["steps"],
           "inflow_volume_m3": out["volumes"]["inflow"], "final_volume_m3": out["volume_end"],
           "relative_mass_error": abs(out["mass_error"]) / out["volumes"]["inflow"],
           "halvings": out["volumes"]["halvings"], "points": {}}
    for k in range(len(pts)):
        lvl = pr["h"][:, k] + zp[k]
        wet = pr["h"][:, k] > 0.01
        res["points"][int(pts[k, 0])] = {
            "bed_m": float(zp[k]), "final_level_m": float(lvl[-1]) if wet[-1] else None,
            "final_depth_m": float(pr["h"][-1, k]), "peak_level_m": float(lvl.max()),
            "level_change_last_6h_m": float(lvl[-1] - lvl[-73]),
            "level_24h_m": float(np.interp(24 * 3600.0, pr["t"], lvl)),
            "arrival_h_rise_1cm": float(pr["t"][np.argmax(pr["h"][:, k] > 0.01)] / 3600)
            if (pr["h"][:, k] > 0.01).any() else None}
    return res, pr, z, out["h"], zp


if __name__ == "__main__":
    fetch()
    which = sys.argv[1:] or ["test2", "test4"]
    path = "results/ea_tests.json"
    res = {}
    if "test4" in which:
        res["test4"] = {"reference_read_by_eye": {str(k): {"peak_depth_m": v[0], "arrival_min": v[1]}
                                                  for k, v in REF_TEST4.items()}, "runs": []}
        fig, ax = plt.subplots(1, 2, figsize=(11, 4))
        for dx, ls in ((20.0, ":"), (10.0, "--"), (5.0, "-")):
            r, pr = test4(dx)
            res["test4"]["runs"].append(r)
            print(f"test4 dx={dx:g}: wall {r['wall_s']:.0f} s, mass err {r['relative_mass_error']:.1e}")
            for k, p in r["points"].items():
                ref = REF_TEST4[k]
                print(f"   point {k}: peak {p['peak_depth_m']:.3f} m (ref ~{ref[0]}), "
                      f"arrival {p['arrival_min_h_gt_1cm']} min (ref ~{ref[1]})")
            for k in range(6):
                ax[0].plot(pr["t"] / 60, pr["h"][:, k], ls, color=f"C{k}",
                           label=f"point {k + 1}" if dx == 5.0 else None)
                ax[1].plot(pr["t"] / 60, pr["speed"][:, k], ls, color=f"C{k}")
        for k, (hp, ta) in REF_TEST4.items():
            ax[0].plot([240], [hp], "x", color=f"C{k - 1}")
        ax[0].set_title("EA Test 4: depth (solid 5 m, dashed 10 m, dotted 20 m; x = report)")
        ax[0].set_xlabel("t [min]")
        ax[0].set_ylabel("h [m]")
        ax[0].legend(fontsize=7)
        ax[1].set_title("EA Test 4: speed [m/s]")
        ax[1].set_xlabel("t [min]")
        fig.tight_layout()
        fig.savefig("figures/8_ea_test4.png", dpi=120)
        plt.close(fig)
    if "test2" in which:
        r, pr, z, hfin, zp = test2()
        res["test2"] = r
        print(f"test2: wall {r['wall_s']:.0f} s, inflow {r['inflow_volume_m3']:.1f} m3, "
              f"final {r['final_volume_m3']:.1f} m3, mass err {r['relative_mass_error']:.1e}")
        for k, p in r["points"].items():
            print(f"   point {k:2d}: bed {p['bed_m']:.3f}  peak {p['peak_level_m']:.3f}  "
                  f"24 h {p['level_24h_m']:.3f}  48 h {p['final_level_m']}  "
                  f"change last 6 h {p['level_change_last_6h_m']:+.4f}  arrival {p['arrival_h_rise_1cm']} h")
        fig, ax = plt.subplots(1, 2, figsize=(11, 4.5))
        im = ax[0].imshow(np.where(hfin > 0.01, hfin, np.nan), origin="lower", cmap="Blues",
                          extent=[0, 2000, 0, 2000])
        ax[0].contour(z, levels=20, colors="k", linewidths=0.3, extent=[0, 2000, 0, 2000])
        ax[0].set_title("EA Test 2: final depth after 48 h [m]")
        fig.colorbar(im, ax=ax[0])
        for k in range(16):
            ax[1].plot(pr["t"] / 3600, pr["h"][:, k] + zp[k], lw=1, label=f"{k + 1}")
        ax[1].set_xlabel("t [h]")
        ax[1].set_ylabel("water level [m] (dry points show the bed)")
        ax[1].set_title("EA Test 2: level at the 16 depression centres")
        ax[1].legend(fontsize=6, ncol=4)
        fig.tight_layout()
        fig.savefig("figures/9_ea_test2.png", dpi=120)
        plt.close(fig)
    if "test2study" in which:
        # Point 5 fills about 5 h earlier than in the full models. Guess: the 20 m block mean
        # changes the sills between depressions. Test: finer grid, and point sampling.
        res["test2_point5_study"] = {}
        for dx, sample in ((20.0, "point"), (10.0, "mean")):
            r = test2(dx, sample)[0]
            res["test2_point5_study"][f"{dx:g}m_{sample}"] = r
            p = r["points"]
            print(f"test2 dx={dx:g} {sample}: wall {r['wall_s']:.0f} s, mass err {r['relative_mass_error']:.1e}")
            for k in (4, 5, 6, 8):
                print(f"   point {k}: arrival {p[k]['arrival_h_rise_1cm']} h, 24 h {p[k]['level_24h_m']:.3f}, "
                      f"48 h {p[k]['final_level_m']}")
    old = json.load(open(path)) if os.path.exists(path) else {}   # read late: runs may overlap
    old.update(res)
    with open(path, "w") as f:
        json.dump(old, f, indent=1)
    print("wrote", path)
