"""Blueprint step 3: check the carved river cells against a map of the bridges.

Why: the 20 m LiDAR DTM sees bridge decks (1.7-5.7 m) where the Love River flows under them.
event.river_network() opens ("carves") the cells that block the channel. It finds them with a
least-cost path, not with a map. A carve cell that is not under a bridge removes ground that
is real (a road, a weir or a levee). Then the model lets water pass where none can pass.

Data: OpenStreetMap ways with a "bridge" or a "waterway" tag inside the Kaohsiung box
(Overpass API, query QUERY). OSM is a volunteer map: a missing bridge in OSM does not prove
that no bridge exists. (c) OpenStreetMap contributors, ODbL 1.0.

Test for each carve cell: the distance d from the cell centre to the nearest OSM line.
The 20 m cell is a mean, so a line within 1.5 dx (30 m) can cover the cell. Classes, in order:
    bridge     : a bridge within 30 m. The carve removes a deck. Expected.
    weir/dam   : a weir or dam within 30 m. The carve removes a real obstruction. Error.
    waterway   : an open (not culvert) waterway within 30 m. The channel is real but narrower
                 than a cell, so the DTM cell shows the bank. The carve is right in plan; the
                 cross-section is wrong.
    culvert    : only a culvert within 30 m. Water can pass, but through a pipe.
    none       : no OSM line within 30 m. Suspect: the least-cost path can cut through ground.
Test for each bridge that crosses the network: the deck cells between two channel cells are
either low in the DTM (the LiDAR ground filter removed the deck), carved, or still blocked.

Usage (from projects/flood-sim/):
    python bridges.py fetch <overpass.json>   # convert an Overpass JSON answer to the CSV
    python bridges.py check                   # table, results/bridge_check.json, figure 15
    python bridges.py rerun [sewer_mm_h]      # Gaemi (20 h, sea 0.6 m) without the carve cells
                                              # of class "none" and "weir/dam"
"""
import csv
import json
import sys

import numpy as np
from scipy import ndimage

import catchment
import event

CSV = "events/kaemi/osm_bridges_box.csv"
QUERY = ('[out:json][timeout:60];(way["bridge"](22.6165,120.280,22.6615,120.3285);'
         'way["waterway"](22.6165,120.280,22.6615,120.3285););out geom qt;')
CLASSES = ("bridge", "weir/dam", "waterway", "culvert", "none")
NEAR = 1.5 * event.DX


def fetch(path):
    """Write the bridge and waterway lines in TWD97 [m]. One row for each OSM way."""
    from pyproj import Transformer
    tr = Transformer.from_crs(4326, 3826, always_xy=True)
    d = json.load(open(path, encoding="utf-8"))
    with open(CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["osm_way", "role", "kind", "name", "tunnel", "xy_twd97"])
        for e in d["elements"]:
            t = e.get("tags", {})
            role = "bridge" if "bridge" in t else "waterway"
            kind = t.get("highway") or t.get("railway") or t.get("waterway") or t.get("bridge")
            xy = [tr.transform(p["lon"], p["lat"]) for p in e["geometry"]]
            w.writerow([e["id"], role, kind, t.get("name", ""), t.get("tunnel", ""),
                        ";".join(f"{x:.1f} {y:.1f}" for x, y in xy)])
    print(f"{len(d['elements'])} ways -> {CSV} (OSM base {d['osm3s']['timestamp_osm_base']})")


def read_bridges():
    rows = list(csv.DictReader(open(CSV, encoding="utf-8")))
    for r in rows:
        r["xy"] = np.array([[float(v) for v in p.split()] for p in r["xy_twd97"].split(";")])
    return rows


def classify(lines, px, py):
    """Class index (into CLASSES), nearest line and its distance for each point."""
    groups = [[b for b in lines if b["role"] == "bridge"],
              [b for b in lines if b["role"] == "waterway" and b["kind"] in ("weir", "dam")],
              [b for b in lines if b["role"] == "waterway" and b["kind"] not in ("weir", "dam")
               and not b["tunnel"]],
              [b for b in lines if b["role"] == "waterway" and b["tunnel"]]]
    cls = np.full(np.shape(px), len(CLASSES) - 1)
    best = np.full(np.shape(px), np.inf)
    name = np.full(np.shape(px), "", dtype=object)
    for k in range(len(groups) - 1, -1, -1):          # the first class that matches wins
        for b in groups[k]:
            d = seg_distance(px, py, b["xy"])
            hit = d <= NEAR
            take = hit & ((cls > k) | ((cls == k) & (d < best)))
            cls[take], best[take] = k, d[take]
            name[take] = f"{b['kind']} {b['name']}".strip()
    return cls, best, name


def seg_distance(px, py, xy):
    """Distance from points (px, py) to a polyline xy (n x 2)."""
    best = np.full(np.shape(px), np.inf)
    for (x1, y1), (x2, y2) in zip(xy[:-1], xy[1:]):
        dx, dy = x2 - x1, y2 - y1
        L2 = dx * dx + dy * dy
        s = np.clip(((px - x1) * dx + (py - y1) * dy) / L2, 0, 1) if L2 > 0 else 0.0
        best = np.minimum(best, np.hypot(px - x1 - s * dx, py - y1 - s * dy))
    return best


def line_cells(xy, step=2.0):
    """Grid cells that a polyline passes through (sampled every `step` metres)."""
    out = set()
    for (x1, y1), (x2, y2) in zip(xy[:-1], xy[1:]):
        k = max(int(np.hypot(x2 - x1, y2 - y1) / step), 1)
        for s in np.linspace(0, 1, k + 1):
            i = int((x1 + s * (x2 - x1) - event.X0) // event.DX)
            j = int((y1 + s * (y2 - y1) - event.Y0) // event.DX)
            if 0 <= i < catchment.N and 0 <= j < catchment.N:
                out.add((j, i))
    return out


def check():
    z = catchment.read_moi()
    channel, carve, _ = event.river_network(z)
    wet = channel | carve
    lines = read_bridges()
    jj, ii = np.nonzero(carve)
    px = event.X0 + (ii + 0.5) * event.DX
    py = event.Y0 + (jj + 0.5) * event.DX
    cls, dist, name = classify(lines, px, py)
    # Carve groups: 8-connected pieces of carve cells. A group takes its best class.
    lab, ng = ndimage.label(carve, structure=np.ones((3, 3)))
    groups = []
    for g in range(1, ng + 1):
        k = np.nonzero(lab[jj, ii] == g)[0]
        m = k[np.lexsort((dist[k], cls[k]))[0]]
        groups.append({"cells": int(len(k)), "row": int(jj[k].mean()), "col": int(ii[k].mean()),
                       "max_bed_m": float(z[jj[k], ii[k]].max()),
                       "class": CLASSES[cls[m]], "cells_by_class": [int((cls[k] == c).sum())
                                                                    for c in range(len(CLASSES))],
                       "osm_line": name[m], "distance_m": float(dist[m])})
    # Bridges that cross the network: deck cells on or next to channel cells.
    cross = []
    near_wet = ndimage.binary_dilation(wet, structure=np.ones((3, 3)))
    for b in lines:
        if b["role"] != "bridge":
            continue
        c = np.array([c for c in line_cells(b["xy"]) if near_wet[c]] or [(-1, -1)])
        if c[0, 0] < 0:
            continue
        low, cut = channel[c[:, 0], c[:, 1]], carve[c[:, 0], c[:, 1]]
        if (low | cut).any():
            cross.append({"osm_way": int(b["osm_way"]), "bridge": f"{b['kind']} {b['name']}".strip(),
                          "low_in_dtm": int(low.sum()), "carved": int(cut.sum())})
    res = {"osm_ways": len(lines), "osm_bridges": sum(b["role"] == "bridge" for b in lines),
           "carved_cells": int(carve.sum()),
           "carved_cells_by_class": {c: int((cls == k).sum()) for k, c in enumerate(CLASSES)},
           "bridges_on_network": len(cross),
           "bridges_on_network_open_in_dtm": sum(1 for c in cross if c["carved"] == 0),
           "bridges_on_network_carved": sum(1 for c in cross if c["carved"] > 0),
           "carve_groups": groups, "bridge_crossings": cross}
    with open("results/bridge_check.json", "w") as f:
        f.write(event.dump_json(res))
    print(json.dumps({k: v for k, v in res.items() if not isinstance(v, list)}, indent=1))
    print("| group | cells | class | cells " + "/".join(CLASSES) + " | max bed [m] | OSM line | d [m] |")
    print("|---|---|---|---|---|---|---|")
    for n, g in enumerate(groups, 1):
        print(f"| {n} | {g['cells']} | {g['class']} | {'/'.join(map(str, g['cells_by_class']))} | "
              f"{g['max_bed_m']:.2f} | {g['osm_line']} | {g['distance_m']:.0f} |")
    plot(z, channel, lines, cls, jj, ii, groups)
    return res


def suspect_mask(z):
    """Carve cells of class "none" or "weir/dam"."""
    _, carve, _ = event.river_network(z)
    jj, ii = np.nonzero(carve)
    cls, _, _ = classify(read_bridges(), event.X0 + (ii + 0.5) * event.DX,
                         event.Y0 + (jj + 0.5) * event.DX)
    bad = np.isin(cls, [CLASSES.index("none"), CLASSES.index("weir/dam")])
    m = np.zeros_like(carve)
    m[jj[bad], ii[bad]] = True
    return m


def rerun(sewer_mm_h=20.0):
    """One change against event_gaemi_tide0.6_sewer<I>_r10: the suspect carve cells stay closed."""
    m = suspect_mask(catchment.read_moi())
    print(f"uncarve {int(m.sum())} cells")
    event.gaemi(20.0, 0.6, sewer_mm_h, tag=f"gaemi_tide0.6_sewer{sewer_mm_h:g}_r10_osmcarve",
                bed_opts={"uncarve": m})


def plot(z, channel, lines, cls, jj, ii, groups):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ext = [event.X0 / 1000, (event.X0 + catchment.N * event.DX) / 1000,
           event.Y0 / 1000, (event.Y0 + catchment.N * event.DX) / 1000]
    fig, ax = plt.subplots(figsize=(10, 10))
    lo, hi = np.percentile(z, [1, 99])
    ax.imshow(z, origin="lower", cmap="Greys", extent=ext, vmin=lo, vmax=hi)
    ax.imshow(np.where(channel, 1.0, np.nan), origin="lower", cmap="Blues", vmin=0, vmax=1.5,
              extent=ext)
    for b in lines:
        style = ("-", "orange", 1.0) if b["role"] == "bridge" else \
            ((":", "purple", 0.8) if b["tunnel"] else ("-", "purple", 0.6))
        ax.plot(b["xy"][:, 0] / 1000, b["xy"][:, 1] / 1000, style[0], color=style[1], lw=style[2])
    x = (event.X0 + (ii + 0.5) * event.DX) / 1000
    y = (event.Y0 + (jj + 0.5) * event.DX) / 1000
    colors = ("green", "black", "deepskyblue", "magenta", "red")
    for k, c in enumerate(CLASSES):
        m = cls == k
        ax.scatter(x[m], y[m], s=12, c=colors[k], marker="s", label=f"carve cell: {c} ({m.sum()})")
    for n, g in enumerate(groups, 1):
        ax.annotate(str(n), ((event.X0 + (g["col"] + 0.5) * event.DX) / 1000,
                             (event.Y0 + (g["row"] + 0.5) * event.DX) / 1000), fontsize=7,
                    color="k", xytext=(4, 4), textcoords="offset points")
    ax.plot([], [], "-", color="orange", label="OSM bridge")
    ax.plot([], [], "-", color="purple", label="OSM waterway (dotted: culvert)")
    ax.legend(loc="upper right", fontsize=8)
    ax.set_xlabel("TWD97 x [km]")
    ax.set_ylabel("TWD97 y [km]")
    ax.set_title("Carved channel cells against OSM bridges and waterways (blue = low cells)")
    fig.tight_layout()
    fig.savefig("figures/15_bridge_check.png", dpi=110)
    plt.close(fig)


if __name__ == "__main__":
    if sys.argv[1] == "fetch":
        fetch(sys.argv[2])
    elif sys.argv[1] == "check":
        check()
    elif sys.argv[1] == "rerun":
        rerun(float(sys.argv[2]) if len(sys.argv) > 2 else 20.0)
