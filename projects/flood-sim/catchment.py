"""Blueprint step 3a: build the 5 km x 5 km model bed for the real catchment.

Site choice: see SITE_SELECTION.md. Event: Typhoon Gaemi, 23-26 July 2024.

Boxes (TWD97 / TM2 zone 121, EPSG:3826; 250 x 250 cells of 20 m):
    kaohsiung  Sanmin and the Love River basin. Cell centres x 176000-180980 m,
               y 2502000-2506980 m. They are the MOI DTM nodes. The Love River mouth is
               near the south-west corner.
    tainan     Yongkang and Rende (first choice, rejected). Used only for the Copernicus test.

Bed sources:
    MOI 20 m DTM (bare earth, TWVD2001 heights). Format: one XYZ text file per 1:5000 map
        sheet (*dem.grd) and one header (*dem.hdr, Big5 text). The Kaohsiung sheets in the
        box are LiDAR (RIEGL VQ-1560II); the header gives 20240628 as the original data
        date and 20241130 as the DTM date. The crop step writes the box to a small file that
        the repository keeps: inputs/kaohsiung_sanmin_dtm20.asc.gz.
    Copernicus GLO-30 (30 m DSM with buildings and trees, EGM2008 heights): a stand-in test
        only. It is not usable for urban rain-on-grid (see the README).

Terrain checks (no flow model needed):
    - closed depressions: volume of water that the bed holds without an outlet
      (priority-flood fill from the box edge).
    - edge levels: where water can leave the box.

Outputs: results/catchment_<box>_<source>.json, figures/12_catchment_<box>_<source>.png,
         results/catchment_<box>_<source>.npz (not committed)
Usage (from projects/flood-sim/):
    python catchment.py crop <folder with the unzipped MOI *dem.grd and *dem.hdr files>
    python catchment.py kaohsiung moi
    python catchment.py tainan copernicus
"""
import glob
import gzip
import heapq
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

CRS = "EPSG:3826"
DX, N = 20.0, 250
# Lower-left corner of the grid (cell edge, not centre).
BOXES = {"kaohsiung": (175990.0, 2501990.0), "tainan": (170540.0, 2543380.0)}
MOI_FILE = "inputs/kaohsiung_sanmin_dtm20.asc.gz"
COP_TILES = ["Copernicus_DSM_COG_10_N22_00_E120_00_DEM", "Copernicus_DSM_COG_10_N23_00_E120_00_DEM"]
COP_URL = "https://copernicus-dem-30m.s3.amazonaws.com/{0}/{0}.tif"
HDR_FIELDS = ["sheet_name", "sheet_id", "datum", "vertical_datum", "scale", "dx", "dy",
              "n_points", "ncols", "nrows", "e_sw", "n_sw", "production_code", "production_equipment",
              "sensor", "flight_height_m", "z_max_m", "z_min_m", "z_mean_m", "original_data_date",
              "original_data_unit", "dtm_date", "dtm_unit"]


def read_hdr(path):
    lines = open(path, "rb").read().decode("big5", errors="replace").splitlines()
    return dict(zip(HDR_FIELDS, lines))


def crop_moi(folder, box="kaohsiung"):
    """Cut the box out of the MOI sheets. Write an ESRI ASCII grid (gzip) with a provenance header."""
    x0, y0 = BOXES[box]
    xc = x0 + DX * (np.arange(N) + 0.5)
    yc = y0 + DX * (np.arange(N) + 0.5)
    z = np.full((N, N), np.nan)
    sheets = []
    for g in sorted(glob.glob(os.path.join(folder, "*dem.grd"))):
        a = np.fromfile(g, sep=" ").reshape(-1, 3)
        i = np.rint((a[:, 0] - xc[0]) / DX).astype(int)
        j = np.rint((a[:, 1] - yc[0]) / DX).astype(int)
        ok = (i >= 0) & (i < N) & (j >= 0) & (j < N)
        if not ok.any():
            continue
        if np.abs(a[ok, 0] - xc[i[ok]]).max() > 1e-6 or np.abs(a[ok, 1] - yc[j[ok]]).max() > 1e-6:
            raise RuntimeError(f"{g}: DTM nodes are not on the model cell centres")
        z[j[ok], i[ok]] = a[ok, 2]
        h = read_hdr(g.replace(".grd", ".hdr"))
        sheets.append({k: h[k] for k in ("sheet_id", "sheet_name", "datum", "vertical_datum", "production_code",
                                         "sensor", "original_data_date", "dtm_date")} | {"points_in_box": int(ok.sum())})
    missing = int(np.isnan(z).sum())
    os.makedirs("inputs", exist_ok=True)
    with gzip.open(MOI_FILE, "wt") as f:
        for s in sheets:
            f.write("# sheet " + json.dumps(s, ensure_ascii=False) + "\n")
        f.write(f"ncols {N}\nnrows {N}\nxllcorner {x0}\nyllcorner {y0}\ncellsize {DX}\nNODATA_value -9999\n")
        np.savetxt(f, np.where(np.isnan(z), -9999, z)[::-1], fmt="%.2f")
    print(f"wrote {MOI_FILE}: {len(sheets)} sheets, {missing} cells without data")
    for s in sheets:
        print("  ", s)
    return z


def read_moi():
    head, rows = {}, []
    with gzip.open(MOI_FILE, "rt") as f:
        lines = [ln for ln in f if not ln.startswith("#")]
    for ln in lines[:6]:
        k, v = ln.split()
        head[k.lower()] = float(v)
    z = np.loadtxt(lines[6:])[::-1]
    z[z == head["nodata_value"]] = np.nan
    return z


def read_copernicus(box):
    import urllib.request
    import rasterio
    from rasterio.warp import Resampling, reproject
    x0, y0 = BOXES[box]
    os.makedirs("data/catchment", exist_ok=True)
    z = np.full((N, N), np.nan)
    transform = rasterio.transform.from_origin(x0, y0 + N * DX, DX, DX)    # row 0 = north
    for t in COP_TILES:
        p = os.path.join("data/catchment", t + ".tif")
        if not os.path.exists(p):
            urllib.request.urlretrieve(COP_URL.format(t), p)
        with rasterio.open(p) as src:
            part = np.full((N, N), np.nan)
            reproject(rasterio.band(src, 1), part, dst_transform=transform, dst_crs=CRS,
                      dst_nodata=np.nan, resampling=Resampling.bilinear)
        z = np.where(np.isnan(z), part, z)
    return z[::-1].copy()


def fill_depressions(z):
    """Priority-flood fill from the box edge: the lowest level at which each cell can drain."""
    ny, nx = z.shape
    fill = np.full_like(z, np.inf)
    heap = []
    for j in range(ny):
        for i in range(nx):
            if j in (0, ny - 1) or i in (0, nx - 1):
                fill[j, i] = z[j, i]
                heapq.heappush(heap, (z[j, i], j, i))
    while heap:
        c, j, i = heapq.heappop(heap)
        if c > fill[j, i]:
            continue
        for a, b in ((j + 1, i), (j - 1, i), (j, i + 1), (j, i - 1)):
            if 0 <= a < ny and 0 <= b < nx:
                v = max(c, z[a, b])
                if v < fill[a, b]:
                    fill[a, b] = v
                    heapq.heappush(heap, (v, a, b))
    return fill


def check(box, source):
    z = read_moi() if source == "moi" else read_copernicus(box)
    nodata = np.isnan(z)
    if nodata.any():
        raise RuntimeError(f"{int(nodata.sum())} model cells have no bed value")
    x0, y0 = BOXES[box]
    fill = fill_depressions(z)
    dep = fill - z
    gy, gx = np.gradient(z, DX)
    slope = np.hypot(gx, gy)
    res = {"box": box, "source": source, "crs": CRS, "x0": x0, "y0": y0, "dx": DX, "n": N,
           "bed_min_m": float(z.min()), "bed_max_m": float(z.max()), "bed_mean_m": float(z.mean()),
           "bed_fraction_below_1m": float((z < 1.0).mean()),
           "slope_median": float(np.median(slope)), "slope_p90": float(np.percentile(slope, 90)),
           "depression_volume_m3": float(dep.sum() * DX * DX),
           "depression_volume_mm_over_box": float(dep.mean() * 1000),
           "depression_area_fraction_gt_5cm": float((dep > 0.05).mean()),
           "edge_sides_mean_m": {"south": float(z[0].mean()), "north": float(z[-1].mean()),
                                 "west": float(z[:, 0].mean()), "east": float(z[:, -1].mean())}}
    tag = f"{box}_{source}"
    os.makedirs("results", exist_ok=True)
    np.savez_compressed(f"results/catchment_{tag}.npz", z=z, fill=fill)
    with open(f"results/catchment_{tag}.json", "w") as f:
        json.dump(res, f, indent=1)
    print(json.dumps(res, indent=1))
    ext = [x0 / 1000, (x0 + N * DX) / 1000, y0 / 1000, (y0 + N * DX) / 1000]
    fig, ax = plt.subplots(1, 2, figsize=(12, 5))
    lo, hi = np.percentile(z, [1, 99])
    im = ax[0].imshow(z, origin="lower", cmap="terrain", extent=ext, vmin=lo, vmax=hi)
    fig.colorbar(im, ax=ax[0], label="bed [m] (1-99 percentile colour range)")
    ax[0].set_title(f"Bed, {box}, {source}, 20 m grid")
    im = ax[1].imshow(np.where(dep > 0.05, dep, np.nan), origin="lower", cmap="Blues", extent=ext)
    fig.colorbar(im, ax=ax[1], label="depth [m]")
    ax[1].set_title(f"Closed depressions (> 5 cm): {res['depression_volume_mm_over_box']:.0f} mm over the box")
    for a in ax:
        a.set_xlabel("TWD97 x [km]")
        a.set_ylabel("TWD97 y [km]")
    fig.tight_layout()
    os.makedirs("figures", exist_ok=True)
    fig.savefig(f"figures/12_catchment_{tag}.png", dpi=120)
    plt.close(fig)


if __name__ == "__main__":
    if sys.argv[1] == "crop":
        crop_moi(sys.argv[2])
    else:
        check(sys.argv[1], sys.argv[2])
