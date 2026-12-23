"""Blueprint step 3a: build the 5 km x 5 km model bed for the real catchment.

Catchment: Yongkang and Rende, Tainan (the urban 5 km box with the most IoW flood sensors).
Grid: 250 x 250 cells of 20 m in TWD97 / TM2 zone 121 (EPSG:3826).
    x from 170540 to 175540 m, y from 2543380 to 2548380 m.

Bed sources (choose with the first argument):
    copernicus  Copernicus GLO-30 (30 m, a DSM: it includes buildings and trees; heights
                above EGM2008). A stand-in only, until the MOI 20 m DTM is available.
    moi PATH    MOI 20 m DTM (a bare-earth DTM). PATH is a raster file that rasterio can
                read, for example the .grd/.tif from the MOI zip.
The source is resampled to the model grid with bilinear interpolation.

Terrain checks (no flow model needed):
    - closed depressions: volume and area of water that the bed can hold without an outlet
      (priority-flood fill from the box edge). Rain must fill these before water moves on.
    - the lowest edge cells: where water can leave the box.

Outputs: results/catchment_<source>.npz (not committed), results/catchment_<source>.json,
         figures/12_catchment_<source>.png
Usage (from projects/flood-sim/):
    python catchment.py copernicus
    python catchment.py moi /path/to/dtm.tif
"""
import heapq
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from rasterio.warp import Resampling, reproject

CRS = "EPSG:3826"
X0, Y0, DX, N = 170540.0, 2543380.0, 20.0, 250
COP_TILES = ["Copernicus_DSM_COG_10_N22_00_E120_00_DEM", "Copernicus_DSM_COG_10_N23_00_E120_00_DEM"]
COP_URL = "https://copernicus-dem-30m.s3.amazonaws.com/{0}/{0}.tif"
DATA = "data/catchment"


def fetch_copernicus():
    import urllib.request
    os.makedirs(DATA, exist_ok=True)
    paths = []
    for t in COP_TILES:
        p = os.path.join(DATA, t + ".tif")
        if not os.path.exists(p):
            urllib.request.urlretrieve(COP_URL.format(t), p)
        paths.append(p)
    return paths


def to_model_grid(paths):
    """Bilinear resample of one or more rasters onto the model grid (row 0 = south)."""
    z = np.full((N, N), np.nan)
    transform = rasterio.transform.from_origin(X0, Y0 + N * DX, DX, DX)    # row 0 = north
    for p in paths:
        with rasterio.open(p) as src:
            part = np.full((N, N), np.nan)
            reproject(rasterio.band(src, 1), part, dst_transform=transform, dst_crs=CRS,
                      dst_nodata=np.nan, resampling=Resampling.bilinear)
        z = np.where(np.isnan(z), part, z)
    if np.isnan(z).any():
        raise RuntimeError(f"{np.isnan(z).sum()} model cells have no bed value")
    return z[::-1].copy()


def fill_depressions(z):
    """Priority-flood fill from the box edge: the lowest level at which each cell can drain.

    Water that falls in a cell with fill > z cannot leave the box until it reaches the fill
    level. fill - z is the depth of that closed depression.
    """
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


def main(source, path=None):
    paths = fetch_copernicus() if source == "copernicus" else [path]
    z = to_model_grid(paths)
    fill = fill_depressions(z)
    dep = fill - z
    gy, gx = np.gradient(z, DX)
    slope = np.hypot(gx, gy)
    edge = np.concatenate([z[0], z[-1], z[1:-1, 0], z[1:-1, -1]])
    res = {"source": source, "crs": CRS, "x0": X0, "y0": Y0, "dx": DX, "n": N,
           "bed_min_m": float(z.min()), "bed_max_m": float(z.max()), "bed_mean_m": float(z.mean()),
           "slope_median": float(np.median(slope)), "slope_p90": float(np.percentile(slope, 90)),
           "depression_volume_m3": float(dep.sum() * DX * DX),
           "depression_volume_mm_over_box": float(dep.mean() * 1000),
           "depression_area_fraction_gt_5cm": float((dep > 0.05).mean()),
           "edge_min_m": float(edge.min()),
           "edge_sides_mean_m": {"south": float(z[0].mean()), "north": float(z[-1].mean()),
                                 "west": float(z[:, 0].mean()), "east": float(z[:, -1].mean())}}
    os.makedirs("results", exist_ok=True)
    np.savez_compressed(f"results/catchment_{source}.npz", z=z, fill=fill)
    with open(f"results/catchment_{source}.json", "w") as f:
        json.dump(res, f, indent=1)
    print(json.dumps(res, indent=1))
    ext = [X0 / 1000, (X0 + N * DX) / 1000, Y0 / 1000, (Y0 + N * DX) / 1000]
    fig, ax = plt.subplots(1, 2, figsize=(12, 5))
    im = ax[0].imshow(z, origin="lower", cmap="terrain", extent=ext)
    fig.colorbar(im, ax=ax[0], label="bed [m]")
    ax[0].set_title(f"Bed, {source}, 20 m grid")
    im = ax[1].imshow(np.where(dep > 0.05, dep, np.nan), origin="lower", cmap="Blues", extent=ext)
    fig.colorbar(im, ax=ax[1], label="depth [m]")
    ax[1].set_title(f"Closed depressions (> 5 cm): {res['depression_volume_mm_over_box']:.0f} mm over the box")
    for a in ax:
        a.set_xlabel("TWD97 x [km]")
        a.set_ylabel("TWD97 y [km]")
    fig.tight_layout()
    os.makedirs("figures", exist_ok=True)
    fig.savefig(f"figures/12_catchment_{source}.png", dpi=120)
    plt.close(fig)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
