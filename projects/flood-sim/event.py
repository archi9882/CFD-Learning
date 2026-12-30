"""Blueprint step 3b: run a rain event on the real catchment (Kaohsiung Sanmin, 20 m grid).

Governing equations: the 2D shallow water equations of swe2d.py (mass, x and y momentum,
Manning friction, rain R and a loss rate I):

    dh/dt + div(h U) = R - I

Model of the city (each item is a simplification that changes the result):
    - Bed: MOI 20 m LiDAR DTM (bare earth, TWVD2001). Buildings are not in the bed. One uniform
      Manning n stands for roads, roofs and walls together.
    - Sewers and pumps: not modelled as pipes. Option: a uniform loss rate I [mm/h] that removes
      at most I from each wet cell ("sewer capacity as a sink"). I = 0 means no sewers at all.
      The water that the sink removes never comes back (no surcharge, no outfall to the river).
      The sink acts only outside the river network (channel and carved cells): sewers drain
      streets into the river, not the river itself. (Before 2026-12-29 it acted everywhere, and
      at 64.5 mm/h it removed more water than the rain gave; the tide cells refilled the river.)
      Option "backwater" (2026-12-30): each street cell drains to its nearest river cell (the
      outfall). A pipe that runs full carries Q ~ sqrt(dH) (energy equation, loss K v^2/2g).
      The driving head is dH = E - max(eta_r, z_out): E = z + h at the street inlet, eta_r the
      model river level at the outfall, z_out the outfall level. So the sink is
          I = I0 * sqrt(clip((E - eta_r) / (E - z_out), 0, 1))   if eta_r > z_out,  I0 otherwise.
      A river above the street water level stops the sink (no reverse flow: the model has no
      surcharge). z_out = the assumed sea level (outfalls drain freely at the normal tide).
      Assumptions (guesses): nearest river cell = outfall; one z_out for all outfalls; the
      pipe runs full at I0 when the outfall is free; no flap gates, no pumps.
      design_rate() gives an independent I from the design rule (rational method Q = C i A):
      the pipes carry C * i(t_c, T), with i from the Kaohsiung Horner formula
      i = A / (t + B)^c [mm/h, t in min] (NLMA storm sewer design guide 2020, table 3-4).
    - Love River: the LiDAR sees the water surface, not the river bed. So the channel has no
      depth below the survey water level, and bridge decks cut the channel into closed ponds.
      condition_bed() finds the channel, opens the bridge cells (carve) and can lower the
      channel by an assumed depth. Both are guesses that a cross-section survey must check.
    - Tide: the water level in the tidal cells at the box edge (the river mouth and the canal
      at the south-west corner) follows a tide series (swe2d "stage" cells).
    - Other box edges: "outflow" (swe2d): water that reaches them leaves the box; none enters.

Inputs for Gaemi (events/kaemi/, collected by the data thread; see DATA_SOURCES.md):
    cwa_rain10min_colife_official.csv     official: 14 CWA gauges, rain [mm] in the 10 min that end
                                          at time_utc. Spread by inverse distance squared.
    flood_depth_colife_official_box.csv   official: Civil IoT flood sensors, depth above road [cm].
    cwa_codis_hourly_github_raingel.csv   cross-check: the same gauges, hourly (third-party copy).
    flood_depth_kiang_box.csv             cross-check: sensor snapshots (third-party copy).
    Tide and Love River level: not available. A constant sea level is assumed. A tide CSV
    (columns time, level_m in m TWVD2001) can replace the constant (gaemi tide argument).

Usage (from projects/flood-sim/):
    python event.py synthetic [hours]     # pipeline and runtime test with a made-up storm
    python event.py design                # Kaohsiung design rain table and sewer sink rates
    python event.py gaemi [hours] [tide_m|tide.csv] [sewer_mm_h] [10min|hourly]
                                          # Typhoon Gaemi from t0 = 2024-07-24 12:00 UTC
                                          # defaults: 30 h, tide 0.6 m (assumed), no sewer,
                                          # official 10 min rain
    python event.py event <name> <sewer_mm_h> [tide_m] [bw]
                                          # bw: sewer sink with the outfall backwater rule
                                          # any event of events/events.json (10 min rain)
    python event.py plot <tag>            # redraw an event figure from results/
    python event.py score <tag> ...       # compare a saved run with the sensors again
    python event.py table <tag> ...       # metrics table (Markdown) for the README
"""
import csv
import datetime as dtm
import heapq
import json
import os
import sys

import numpy as np
from scipy import ndimage

import catchment
import swe2d

DX = catchment.DX
X0, Y0 = catchment.BOXES["kaohsiung"]


# Kaohsiung weather station, Horner fits (A, B, c) of the Water Resources Agency.
# Source: NLMA, storm sewer design guide (2020-09), table 3-4. Data years (ROC): 2 and 5 yr
# 37-39 and 49-104; 3 yr 49-89 (the guide has no longer fit for 3 yr).
KAOHSIUNG_HORNER = {2: (781.267, 12.938, 0.607), 3: (869.887, 15.274, 0.639),
                    5: (1445.556, 32.397, 0.635)}


def design_intensity(t_min, T=5):
    """Design rain intensity [mm/h] for duration t_min [min] and return period T [yr]."""
    a, b, c = KAOHSIUNG_HORNER[T]
    return a / (np.asarray(t_min, dtype=float) + b) ** c


def design_rate(T=5, tc_min=60.0, runoff_c=0.79):
    """Sewer sink rate [mm/h] = C * i(t_c, T): the flow per unit area that the design pipes carry.

    T = 5 yr: the old rule for provincial cities (Kaohsiung). C = 0.79: median for residential
    areas (guide table 3-8). t_c = 60 min: an assumed trunk concentration time. All three are
    choices, not data from the Kaohsiung plans.
    """
    return float(runoff_c * design_intensity(tc_min, T))


# ---------------------------------------------------------------- bed and river channel

def river_network(z, level=0.8, min_size=10, max_carve=60):
    """Cells of the tidal river network, and the bridge cells that block it.

    A cell is "low" if z < level. LiDAR gives the water surface there (about 0.1 m TWVD2001
    in July 2024). Bridge decks and weirs (1.7-5.7 m) break the low cells into closed pieces.
    The network starts as the low pieces that touch the south or west box edge (the sea).
    Each other low piece with at least `min_size` cells is joined by the path of least
    "excess height": cost of a cell = max(z - level, 0) + 0.01, summed along a 4-neighbour
    path (Dijkstra from the network). A path through a short bridge costs less than a path
    over the streets, so the path follows the river. The cells on the path that are not low
    are the carve cells. A piece that needs more than `max_carve` carve cells stays closed.
    Pieces are found with 8-neighbour connectivity, because a narrow channel that runs at 45
    degrees is a chain of cells that touch only at corners. The model exchanges water only
    through cell faces, so such a channel is a row of closed pits. For each corner contact in
    the network, the lower of the two side cells is carved too.
    Returns (channel, carve, report). The carve cells are a guess: compare them with a map of
    the bridges before you trust them.
    """
    ny, nx = z.shape
    low = z < level
    lab, n = ndimage.label(low, structure=np.ones((3, 3)))
    edge = np.concatenate([lab[0, :][low[0, :]], lab[:, 0][low[:, 0]]])
    sea = set(np.unique(edge).tolist())
    net = np.isin(lab, list(sea))
    cost = np.maximum(z - level, 0.0) + 0.01
    dist = np.full(z.shape, np.inf)
    parent = np.full(z.shape, -1, dtype=np.int64)
    heap = [(0.0, j, i) for j, i in zip(*np.nonzero(net))]
    for _, j, i in heap:
        dist[j, i] = 0.0
    heapq.heapify(heap)
    while heap:
        d, j, i = heapq.heappop(heap)
        if d > dist[j, i]:
            continue
        for a, b in ((j + 1, i), (j - 1, i), (j, i + 1), (j, i - 1)):
            if 0 <= a < ny and 0 <= b < nx and d + cost[a, b] < dist[a, b]:
                dist[a, b] = d + cost[a, b]
                parent[a, b] = j * nx + i
                heapq.heappush(heap, (dist[a, b], a, b))
    sizes = ndimage.sum(low, lab, range(1, n + 1))
    carve = np.zeros_like(low)
    report = []
    for c in range(1, n + 1):
        if c in sea or sizes[c - 1] < min_size:
            continue
        m = lab == c
        j, i = divmod(int(np.argmin(np.where(m, dist, np.inf))), nx)
        path = []
        while not net[j, i]:
            path.append((j, i))
            j, i = divmod(int(parent[j, i]), nx)
        cut = [(a, b) for a, b in path if not low[a, b]]
        rr, cc = np.nonzero(m)
        item = {"cells": int(sizes[c - 1]), "rows": [int(rr.min()), int(rr.max())],
                "cols": [int(cc.min()), int(cc.max())], "carve_cells": len(cut),
                "carve_max_bed_m": float(max([z[a, b] for a, b in cut], default=0.0)),
                "joined": len(cut) <= max_carve}
        report.append(item)
        if item["joined"]:
            net |= m
            for a, b in cut:
                carve[a, b] = True
    channel = net & low
    # Corner contacts: two network cells on a diagonal with no open face path between them.
    wet = channel | carve
    for dj, di in ((1, 1), (1, -1)):
        for j in range(ny - 1):
            for i in range(max(0, -di), min(nx, nx - di)):
                a, b = j + dj, i + di
                if wet[j, i] and wet[a, b] and not (wet[a, i] or wet[j, b]):
                    c = (a, i) if z[a, i] <= z[j, b] else (j, b)
                    carve[c] = True
                    wet[c] = True
    return channel, carve, report


def condition_bed(z, level=0.8, min_size=10, max_carve=60, carve_to=None, depth=0.0, uncarve=None):
    """Model bed: open the bridge cells and (option) lower the channel by `depth` metres.

    carve_to: bed level for the carved cells [m]; default = the median of the channel cells.
    uncarve: boolean mask of cells that must keep the DTM level (for example the carve cells
    that bridges.py finds far from any OSM bridge or waterway).
    """
    channel, carve, pieces = river_network(z, level, min_size, max_carve)
    if uncarve is not None:
        carve = carve & ~uncarve
    zc = z.copy()
    base = float(np.median(z[channel])) if carve_to is None else carve_to
    zc[carve] = np.minimum(zc[carve], base)
    wet = channel | carve
    zc[wet] -= depth
    info = {"channel_cells": int(channel.sum()), "carved_cells": int(carve.sum()),
            "carve_level_m": base, "channel_depth_added_m": depth,
            "carve_max_removed_m": float((z - zc)[carve].max()) if carve.any() else 0.0,
            "closed_pieces": pieces}
    return zc, wet, info


def tidal_cells(z, wet):
    """Edge cells of the channel: they get the tide level."""
    m = np.zeros_like(wet)
    m[0, :] = wet[0, :]
    m[:, 0] = wet[:, 0]
    return np.nonzero(m)


def fill_from(z, seeds, level):
    """Initial water: cells that the sea at `level` reaches from the seed cells (4-neighbour).

    It is a flood fill, not a bathtub: a low area behind higher ground stays dry.
    Returns h = level - z in the reached cells, 0 elsewhere.
    """
    ny, nx = z.shape
    reach = np.zeros(z.shape, dtype=bool)
    todo = [(j, i) for j, i in zip(*seeds) if z[j, i] < level]
    for j, i in todo:
        reach[j, i] = True
    while todo:
        j, i = todo.pop()
        for a, b in ((j + 1, i), (j - 1, i), (j, i + 1), (j, i - 1)):
            if 0 <= a < ny and 0 <= b < nx and not reach[a, b] and z[a, b] < level:
                reach[a, b] = True
                todo.append((a, b))
    return np.where(reach, level - z, 0.0)


def cell_of(x, y):
    """Grid index (row, col) of a TWD97 point. Row 0 is the south edge."""
    i = int((x - X0) // DX)
    j = int((y - Y0) // DX)
    if not (0 <= i < catchment.N and 0 <= j < catchment.N):
        raise ValueError(f"point ({x}, {y}) is outside the box")
    return j, i


# ---------------------------------------------------------------- forcing

def read_series(path, t0):
    """CSV with a 'time' column. Returns (t [s after t0], {column: values})."""
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    t = np.array([(dtm.datetime.fromisoformat(r["time"]) - t0).total_seconds() for r in rows])
    cols = {k: np.array([float(r[k]) if r[k] != "" else np.nan for r in rows])
            for k in rows[0] if k != "time"}
    return t, cols


def rain_field(t_end_s, depth_mm, stations=None, power=2.0, period=3600.0):
    """Rain rate function rain(t) [m/s] from gauge depths per interval.

    t_end_s: end time of each interval [s]; depth_mm: {station: depth in that interval [mm]}.
    period: interval length [s] (3600 for hourly gauges, 600 for 10 min values).
    The rate is constant in each interval (the gauge gives no finer detail).
    stations: {name: (x, y)}. With more than one station: inverse distance weights.
    A missing value (NaN) is left out of that hour's weights; an hour with no value gets 0.
    """
    names = list(depth_mm)
    D = np.array([depth_mm[k] for k in names])                    # (stations, hours)
    rate = D / 1000.0 / period
    if len(names) == 1:
        W = np.ones((1, 1, 1))
    else:
        yc = Y0 + (np.arange(catchment.N) + 0.5) * DX
        xc = X0 + (np.arange(catchment.N) + 0.5) * DX
        XX, YY = np.meshgrid(xc, yc)
        W = np.array([1.0 / np.maximum(np.hypot(XX - stations[k][0], YY - stations[k][1]), DX) ** power
                      for k in names])
    cache = {}

    def rain(t):
        k = int(np.searchsorted(t_end_s, t, side="right"))
        if k >= len(t_end_s) or t < t_end_s[0] - period:
            return 0.0
        if k not in cache:
            ok = ~np.isnan(rate[:, k])
            if not ok.any():
                cache[k] = 0.0
            else:
                w = W[ok]
                f = np.tensordot(rate[ok, k], w, axes=1) / w.sum(axis=0)
                cache[k] = float(f.ravel()[0]) if f.size == 1 else f
        return cache[k]
    return rain


def tide_level(t_s, level_m):
    """Linear interpolation of the tide series; constant outside it."""
    def level(t):
        return float(np.interp(t, t_s, level_m))
    return level


# ---------------------------------------------------------------- run

def outfall_cells(wet):
    """Nearest river cell (channel or carved) of every cell: the assumed sewer outfall."""
    _, (jj, ii) = ndimage.distance_transform_edt(~wet, return_indices=True)
    return jj, ii


def backwater_sink(zc, wet, sewer_mm_h, z_out):
    """Sewer sink with outfall backwater: a function sink(t, h) -> rate [m/s] (see the docstring)."""
    i0 = np.where(wet, 0.0, sewer_mm_h / 1000.0 / 3600.0)
    jj, ii = outfall_cells(wet)
    z_r = zc[jj, ii]

    def sink(t, h):
        eta_r = h[jj, ii] + z_r
        e = zc + h
        f = np.sqrt(np.clip((e - eta_r) / np.maximum(e - z_out, 1e-9), 0.0, 1.0))
        return i0 * np.where(eta_r > z_out, f, 1.0)
    return sink


def simulate(z, rain, tide, t_end, n=0.03, sewer_mm_h=0.0, probes=None, probe_dt=600.0,
             bed_opts=None, backend="auto", backwater=False):
    """One event. Returns the swe2d result, the model bed and the bed report."""
    zc, wet, info = condition_bed(z, **(bed_opts or {}))
    cells = tidal_cells(zc, wet)
    h0 = fill_from(zc, cells, tide(0.0))
    bc = {s: "outflow" for s in swe2d.SIDES}
    if backwater:                                               # z_out = sea level at t = 0
        sink = backwater_sink(zc, wet, sewer_mm_h, tide(0.0))
    else:
        sink = np.where(wet, 0.0, sewer_mm_h / 1000.0 / 3600.0)    # no sewer sink in the river
    out = swe2d.run(h0, 0 * h0, 0 * h0, zc, DX, DX, t_end, bc=bc, n=n, rain=rain,
                    infil=sink, probes=probes, probe_dt=probe_dt,
                    stage=lambda t: (cells, tide(t)), backend=backend, dt_max=10.0)
    info["tidal_cells"] = int(len(cells[0]))
    info["sink_cells"] = int((~wet).sum())
    info["initial_volume_m3"] = float(h0.sum() * DX * DX)
    return out, zc, info


def summary(out, info, extra):
    v = out["volumes"]
    res = dict(extra)
    res.update({"bed": info, "steps": out["steps"], "wall_time_s": out["wall_time_s"],
                "backend": out["backend"], "cell_updates_per_s": out["cell_updates_per_s"],
                "rain_m3": v["rain"], "sewer_sink_m3": v["infil"], "boundary_m3": v["boundary"],
                "tide_cells_m3": v["stage"], "clip_m3": v["clip"], "halvings": v["halvings"],
                "mass_error_m3": out["mass_error"],
                "flooded_area_km2_hmax_gt_0p1m": float((out["h_max"] > 0.1).sum() * DX * DX / 1e6),
                "flooded_area_km2_hmax_gt_0p3m": float((out["h_max"] > 0.3).sum() * DX * DX / 1e6)})
    return res


def synthetic(hours=6.0):
    """Made-up storm and tide. Tests the pipeline and the run time only. Not Gaemi."""
    z = catchment.read_moi()
    t_end = hours * 3600.0
    t_hr = np.arange(1, int(np.ceil(hours)) + 1) * 3600.0
    peak = 60.0                                          # mm/h, triangle that peaks in hour 2
    depth = np.maximum(peak * (1 - np.abs(np.arange(len(t_hr)) - 1) / 3.0), 0.0)
    rain = rain_field(t_hr, {"uniform": depth})
    ts = np.linspace(0, t_end, 200)
    tide = tide_level(ts, 0.2 + 0.4 * np.sin(2 * np.pi * ts / (12.42 * 3600)))
    pts = {"mouth": cell_of(176900, 2502100), "sanmin": cell_of(179500, 2505500),
           "upstream": cell_of(177900, 2506000)}
    rows = (np.array([p[0] for p in pts.values()]), np.array([p[1] for p in pts.values()]))
    out, zc, info = simulate(z, rain, tide, t_end, probes=rows)
    res = summary(out, info, {"case": "synthetic", "hours": hours, "rain_mm_per_hour": depth.tolist(),
                              "tide": "0.2 + 0.4 sin(2 pi t / 12.42 h) m (made up)",
                              "manning_n": 0.03, "sewer_mm_h": 0.0, "probes": list(pts)})
    os.makedirs("results", exist_ok=True)
    np.savez_compressed("results/event_synthetic.npz", h_max=out["h_max"], t_arrival=out["t_arrival"],
                        z_model=zc, probe_t=out["probes"]["t"], probe_h=out["probes"]["h"])
    with open("results/event_synthetic.json", "w") as f:
        f.write(dump_json(res))
    print(json.dumps(res, indent=1))
    plot(out, zc, "Synthetic storm (made up, not Gaemi)", "figures/13_event_synthetic.png", pts)


def plot(out, zc, title, path, pts=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ext = [X0 / 1000, (X0 + catchment.N * DX) / 1000, Y0 / 1000, (Y0 + catchment.N * DX) / 1000]
    fig, ax = plt.subplots(1, 2, figsize=(12, 5))
    lo, hi = np.percentile(zc, [1, 99])
    ax[0].imshow(zc, origin="lower", cmap="Greys", extent=ext, vmin=lo, vmax=hi)
    hm = np.where(out["h_max"] > 0.05, out["h_max"], np.nan)
    im = ax[0].imshow(hm, origin="lower", cmap="Blues", extent=ext, vmin=0, vmax=1.5)
    fig.colorbar(im, ax=ax[0], label="peak depth [m] (> 5 cm)")
    ax[0].set_title(title)
    if pts:
        for k, (j, i) in pts.items():
            x, y = (X0 + (i + 0.5) * DX) / 1000, (Y0 + (j + 0.5) * DX) / 1000
            ax[0].plot(x, y, "r^")
            ax[0].annotate(k, (x, y), color="r", fontsize=8)
        p = out["probes"]
        for c, k in enumerate(pts):
            ax[1].plot(p["t"] / 3600, p["h"][:, c], label=k)
        ax[1].legend()
    ax[1].set_xlabel("time [h]")
    ax[1].set_ylabel("depth at probe [m]")
    ax[0].set_xlabel("TWD97 x [km]")
    ax[0].set_ylabel("TWD97 y [km]")
    fig.tight_layout()
    os.makedirs("figures", exist_ok=True)
    fig.savefig(path, dpi=120)
    plt.close(fig)


GAEMI_DIR = "events/kaemi"
GAEMI_T0 = dtm.datetime(2024, 7, 24, 12, tzinfo=dtm.timezone.utc)     # 20:00 local, 07-24


def _utc(s):
    return dtm.datetime.fromisoformat(s.replace("Z", "+00:00"))


def event_info(name):
    """(data folder, t0, run hours) of an event in events/events.json (kaemi = Gaemi)."""
    info = json.load(open("events/events.json", encoding="utf-8"))[name]
    return f"events/{name}", _utc(info["t0_utc"]), info["hours"]


def gaemi_rain(t0=GAEMI_T0):
    """Hourly gauge rain (CWA CODIS archive): {station: (x, y)} and {station: depths}."""
    from pyproj import Transformer
    tr = Transformer.from_crs(4326, 3826, always_xy=True)
    rows = list(csv.DictReader(open(f"{GAEMI_DIR}/cwa_codis_hourly_github_raingel.csv", encoding="utf-8")))
    times = sorted({r["time_utc"] for r in rows})
    t_end = np.array([(_utc(t) - t0).total_seconds() for t in times])
    st, dep = {}, {}
    for r in rows:
        k = r["station_id_or_cell"]
        if k not in st:
            st[k] = tr.transform(float(r["lon"]), float(r["lat"]))
            dep[k] = np.full(len(times), np.nan)
        dep[k][times.index(r["time_utc"])] = float(r["value"]) if r["value"] != "" else np.nan
    keep = t_end > 0                                   # hours that end after t0
    return t_end[keep], {k: v[keep] for k, v in dep.items()}, st


def gaemi_rain10(t0=GAEMI_T0, folder=GAEMI_DIR):
    """Official 10 min gauge rain (CWA via Civil IoT history): t_end, {station: mm}, {station: (x, y)}.

    past10min_mm at time_utc = rain in the 10 min that end there (the hourly check against the
    CODIS archive confirms this convention; see DATA_SOURCES.md). A missing record is NaN.
    """
    from pyproj import Transformer
    tr = Transformer.from_crs(4326, 3826, always_xy=True)
    rows = list(csv.DictReader(open(f"{folder}/cwa_rain10min_colife_official.csv", encoding="utf-8")))
    times = sorted({r["time_utc"] for r in rows})
    index = {t: k for k, t in enumerate(times)}
    t_end = np.array([(_utc(t) - t0).total_seconds() for t in times])
    st, dep = {}, {}
    for r in rows:
        k = r["station_id"]
        if k not in st:
            st[k] = tr.transform(float(r["lon"]), float(r["lat"]))
            dep[k] = np.full(len(times), np.nan)
        dep[k][index[r["time_utc"]]] = float(r["past10min_mm"]) if r["past10min_mm"] != "" else np.nan
    keep = t_end > 0
    return t_end[keep], {k: v[keep] for k, v in dep.items()}, st


SENSOR_FILES = {"official": "flood_depth_colife_official_box.csv", "kiang": "flood_depth_kiang_box.csv"}


def dump_json(res):
    """JSON text: one key per line, but each row of a list of records on one line (a table)."""
    rows = {k: res[k] for k in ("per_sensor", "carve_groups", "bridge_crossings") if k in res}
    bed = dict(res.get("bed", {}))
    pieces = bed.pop("closed_pieces", res.get("bed_closed_pieces"))
    top = {k: v for k, v in res.items() if k not in rows and k not in ("bed", "bed_closed_pieces")}
    if "bed" in res:
        top["bed"] = bed
    text = json.dumps(top, indent=1, default=float)[:-2]
    parts = []
    if pieces is not None:
        parts.append(' "bed_closed_pieces": [\n' + ",\n".join(
            "  " + json.dumps(p, default=float) for p in pieces) + "\n ]")
    for k, v in rows.items():
        parts.append(f' "{k}": [\n' + ",\n".join("  " + json.dumps(r, default=float) for r in v) + "\n ]")
    return text + (",\n" + ",\n".join(parts) if parts else "") + "\n}\n"


def gaemi_sensors(t0=GAEMI_T0, source="official", folder=GAEMI_DIR):
    """Flood sensor series inside the box: list of {name, label, x, y, t [s], depth [m]}."""
    out = {}
    for r in csv.DictReader(open(f"{folder}/{SENSOR_FILES[source]}", encoding="utf-8")):
        if r["in_box"] != "1":
            continue
        s = out.setdefault(r["station_code"], {"name": r["station_code"], "label": r["station_name"],
                                               "x": float(r["twd97_x"]), "y": float(r["twd97_y"]),
                                               "t": [], "depth": []})
        s["t"].append((_utc(r["time_utc"]) - t0).total_seconds())
        s["depth"].append(float(r["depth_cm"]) / 100.0 if r["depth_cm"] != "" else np.nan)
    for s in out.values():
        k = np.argsort(s["t"])
        s["t"], s["depth"] = np.array(s["t"])[k], np.array(s["depth"])[k]
    return list(out.values())


def res_rain_mm(rain, t_end, hours, period=3600.0):
    """Box-mean rain depth [mm] over the run (rate is constant in each interval)."""
    tot = 0.0
    for t in t_end[(t_end > 0) & (t_end <= hours * 3600.0 + 1e-6)]:
        tot += float(np.mean(rain(t - 1.0))) * period * 1000.0
    return tot


def probe_series(sens, ph, owner):
    """Model series for each sensor: centre cell, and the 3 x 3 cell with the highest peak."""
    centre, best = {}, {}
    for s in sens:
        cols = np.nonzero(owner == s["name"])[0]
        centre[s["name"]] = ph[:, cols[4]]
        best[s["name"]] = ph[:, cols[np.argmax(ph[:, cols].max(axis=0))]]
    return centre, best


def level_series(sens, ph, owner, zc):
    """Model depth above the local street level, from the water level.

    A 20 m cell can be a drain or canal cell (bed far below the street). Its depth is not
    what a street sensor sees. Here: street level zg = median bed of the 3 x 3 cells; model
    water level = highest h + z of the wet cells (h > 1 cm) among the 3 x 3; depth =
    max(level - zg, 0).
    """
    out = {}
    for s in sens:
        cols = np.nonzero(owner == s["name"])[0]
        j, i = cell_of(s["x"], s["y"])
        zz = np.array([zc[min(max(j + dj, 0), catchment.N - 1), min(max(i + di, 0), catchment.N - 1)]
                       for dj in (-1, 0, 1) for di in (-1, 0, 1)])
        h = ph[:, cols]
        eta = np.where(h > 0.01, h + zz[None, :], -np.inf).max(axis=1)
        out[s["name"]] = np.maximum(eta - np.median(zz), 0.0)
    return out


def score(tag, sens=None, write=True):
    """Compare a saved run with the sensors (three model values per sensor). Updates the JSON."""
    import metrics
    d = np.load(f"results/event_{tag}.npz")
    res = json.load(open(f"results/event_{tag}.json"))
    hours = res["hours"]
    if sens is None:
        folder, t0, _ = event_info(res.get("event", "kaemi"))
        sens = gaemi_sensors(t0, folder=folder)
    pt, ph, owner, zc = d["probe_t"], d["probe_h"], d["owner"], d["z_model"]
    centre, best = probe_series(sens, ph, owner)
    level = level_series(sens, ph, owner, zc)
    # Sensor records inside the run window only. A sensor with no record there is left out:
    # it carries no observation, so it must not count as "not flooded".
    keep = [(s["t"] >= 0.0) & (s["t"] <= hours * 3600.0) & ~np.isnan(s["depth"]) for s in sens]
    pairs = [(s, k) for s, k in zip(sens, keep) if k.any()]
    sens = [s for s, _ in pairs]
    obs = [{"name": s["name"], "t": s["t"][k], "depth": s["depth"][k]} for s, k in pairs]
    rows_c, sum_c = metrics.compare(obs, pt, centre)
    rows_b, sum_b = metrics.compare(obs, pt, best)
    rows_l, sum_l = metrics.compare(obs, pt, level)
    for r, rb, rl, s in zip(rows_c, rows_b, rows_l, sens):
        j, i = cell_of(s["x"], s["y"])
        r.update({"label": s["label"], "bed_m": float(zc[j, i]), "model_peak_best3x3_m": rb["model_peak_m"],
                  "model_peak_street_m": rl["model_peak_m"],
                  "model_arrival_street_t_s": rl["model_arrival_t_s"]})
    res.update({"compare_centre_cell": sum_c, "compare_best_of_3x3": sum_b,
                "compare_street_level": sum_l, "per_sensor": rows_c})
    if write:
        with open(f"results/event_{tag}.json", "w") as f:
            f.write(dump_json(res))
    return res


def gaemi(hours=30.0, tide_m=0.6, sewer_mm_h=0.0, n=0.03, tag=None, rain_data="10min", bed_opts=None,
          event="kaemi", backwater=False):
    """Typhoon Gaemi on the Kaohsiung box. t0 = 2024-07-24 12:00 UTC.

    rain_data: "10min" (official Civil IoT history files, the default) or "hourly"
    (third-party CODIS archive; the first runs of 2026-12-24 used it).

    The tide and the Love River level are not available (see events/kaemi/DATA_SOURCES.md).
    tide_m is a constant sea level [m TWVD2001] at the river mouth: an assumption.
    tide_m can also be the path of a CSV with columns time (ISO 8601) and level_m.

    event: a name in events/events.json. Another event than "kaemi" takes its data folder and
    t0 from there (10 min rain only); hours=None takes the run hours from there too.

    backwater: sewer sink with the outfall backwater rule (backwater_sink). The run also
    records the river level at the outfall cell of each sensor (owner "outfall:<name>").
    """
    hourly = rain_data == "hourly"
    folder, t0, ev_hours = (GAEMI_DIR, GAEMI_T0, 20.0) if event == "kaemi" else event_info(event)
    if hours is None:
        hours = ev_hours
    if hourly and event != "kaemi":
        raise ValueError("hourly rain exists only for Gaemi")
    if isinstance(tide_m, str):
        ts, cols = read_series(tide_m, t0)
        tide, tide_name = tide_level(ts, cols["level_m"]), os.path.splitext(os.path.basename(tide_m))[0]
    else:
        tide, tide_name = (lambda t: tide_m), f"{tide_m:g}"
    name = "gaemi" if event == "kaemi" else event
    tag = tag or (f"{name}_tide{tide_name}_sewer{sewer_mm_h:g}" + ("" if hourly else "_r10")
                  + ("_bw" if backwater else ""))
    z = catchment.read_moi()
    t_end, dep, st = gaemi_rain() if hourly else gaemi_rain10(t0, folder)
    period = 3600.0 if hourly else 600.0
    rain = rain_field(t_end, dep, st, period=period)
    sens = gaemi_sensors(t0, folder=folder)
    # Probe the 3 x 3 cells around each sensor.
    pj, pi, owner = [], [], []
    for s in sens:
        j, i = cell_of(s["x"], s["y"])
        for dj in (-1, 0, 1):
            for di in (-1, 0, 1):
                pj.append(min(max(j + dj, 0), catchment.N - 1))
                pi.append(min(max(i + di, 0), catchment.N - 1))
                owner.append(s["name"])
    if backwater:
        jj, ii = outfall_cells(condition_bed(z, **(bed_opts or {}))[1])
        for s in sens:
            j, i = cell_of(s["x"], s["y"])
            pj.append(jj[j, i])
            pi.append(ii[j, i])
            owner.append("outfall:" + s["name"])
    probes = (np.array(pj), np.array(pi))
    out, zc, info = simulate(z, rain, tide, hours * 3600.0, n=n, sewer_mm_h=sewer_mm_h,
                             probes=probes, probe_dt=300.0, bed_opts=bed_opts, backwater=backwater)
    owner = np.array(owner)
    outfall = {}
    if backwater:
        ph, zp = out["probes"]["h"], zc[probes]
        outfall["outfall_peak_level_m"] = {o[8:]: float((ph[:, k] + zp[k]).max())
                                        for k, o in enumerate(owner) if o.startswith("outfall:")}
    res = summary(out, info, {
        "case": tag, "event": event, "t0_utc": t0.isoformat(), "hours": hours, "tide_m_twvd2001_assumed": tide_m,
        "sewer_mm_h": sewer_mm_h, "manning_n": n, "sewer_backwater": backwater,
        "rain_data": rain_data, "sensor_data": "official",
        "rain_box_mean_mm": res_rain_mm(rain, t_end, hours, period),
        "rain_stations": list(dep), "sensors_in_box": len(sens), **outfall})
    os.makedirs("results", exist_ok=True)
    np.savez_compressed(f"results/event_{tag}.npz", h_max=out["h_max"], t_arrival=out["t_arrival"],
                        z_model=zc, probe_t=out["probes"]["t"], probe_h=out["probes"]["h"], owner=owner)
    with open(f"results/event_{tag}.json", "w") as f:
        f.write(dump_json(res))
    res = score(tag, sens)
    print(json.dumps({k: v for k, v in res.items() if k not in ("per_sensor", "bed")}, indent=1, default=float))
    replot(tag)


def replot(tag):
    """Draw the figure again from results/event_<tag>.npz and .json."""
    d = np.load(f"results/event_{tag}.npz")
    res = json.load(open(f"results/event_{tag}.json"))
    hours = res["hours"]
    folder, t0, _ = event_info(res.get("event", "kaemi"))
    sens = gaemi_sensors(t0, folder=folder)
    centre, best = probe_series(sens, d["probe_h"], d["owner"])
    level = level_series(sens, d["probe_h"], d["owner"], d["z_model"])
    plot_gaemi(d["h_max"], d["z_model"], sens, d["probe_t"], centre, level, tag, hours, t0)


def table(tags, key="compare_street_level"):
    """Markdown table of the comparison metrics for some Gaemi runs."""
    print(f"Model value: {key}")
    print("| run | peak bias [m] | peak MAE [m] | peak RMSE [m] | H/M/F | CSI | arrival bias [h] "
          "| peak time bias [h] | mass error [m^3] | wall [min] |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for tag in tags:
        r = json.load(open(f"results/event_{tag}.json"))
        c = r[key]
        k = c["contingency"]
        print(f"| {tag} | {c['peak_depth']['bias']:.2f} | {c['peak_depth']['mae']:.2f} | "
              f"{c['peak_depth']['rmse']:.2f} | {k['hits']}/{k['misses']}/{k['false_alarms']} | "
              f"{k['csi']:.2f} | {c['arrival_time_s']['bias'] / 3600:.1f} | "
              f"{c['peak_time_s']['bias'] / 3600:.1f} | {r['mass_error_m3']:.1e} | {r['wall_time_s'] / 60:.0f} |")


def plot_gaemi(h_max, zc, sens, pt, centre, best, tag, hours, t0=GAEMI_T0):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    win = lambda s: (s["t"] >= 0) & (s["t"] <= hours * 3600.0) & ~np.isnan(s["depth"])
    ext = [X0 / 1000, (X0 + catchment.N * DX) / 1000, Y0 / 1000, (Y0 + catchment.N * DX) / 1000]
    fig = plt.figure(figsize=(15, 9))
    ax = fig.add_subplot(1, 2, 1)
    lo, hi = np.percentile(zc, [1, 99])
    ax.imshow(zc, origin="lower", cmap="Greys", extent=ext, vmin=lo, vmax=hi)
    im = ax.imshow(np.where(h_max > 0.1, h_max, np.nan), origin="lower", cmap="Blues",
                   extent=ext, vmin=0, vmax=1.5)
    fig.colorbar(im, ax=ax, label="model peak depth [m] (> 0.1 m)", shrink=0.7)
    for s in sens:
        if not win(s).any():
            continue
        po = np.nanmax(s["depth"][win(s)])
        ax.scatter(s["x"] / 1000, s["y"] / 1000, c=[po], cmap="Reds", vmin=0, vmax=1.5,
                   edgecolors="k", s=50, zorder=3)
        ax.annotate(s["name"][-6:], (s["x"] / 1000, s["y"] / 1000), fontsize=6)
    ax.set_title(f"{tag}: model peak depth; dots = sensor peak (red scale)")
    ax.set_xlabel("TWD97 x [km]")
    ax.set_ylabel("TWD97 y [km]")
    top = sorted([s for s in sens if win(s).any()], key=lambda s: -np.nanmax(s["depth"][win(s)]))[:8]
    pt = pt / 3600
    for k, s in enumerate(top):
        a = fig.add_subplot(4, 4, 3 + (k // 2) * 4 + k % 2)
        a.plot(s["t"] / 3600, s["depth"], "k.", ms=2, label="sensor")
        a.plot(pt, centre[s["name"]], "b-", lw=1, label="model centre")
        a.plot(pt, best[s["name"]], "c--", lw=1, label="model street level")
        a.set_xlim(0, hours)
        a.set_title(f"{s['name'][-6:]} (bed {zc[cell_of(s['x'], s['y'])]:.2f} m)", fontsize=7)
        a.tick_params(labelsize=6)
        if k == 0:
            a.legend(fontsize=5)
    fig.text(0.75, 0.02, f"time [h after {t0:%Y-%m-%d %H:%M} UTC]; depth [m]", ha="center", fontsize=8)
    fig.tight_layout()
    os.makedirs("figures", exist_ok=True)
    fig.savefig(f"figures/14_event_{tag}.png", dpi=110)
    plt.close(fig)


if __name__ == "__main__":
    if sys.argv[1] == "synthetic":
        synthetic(float(sys.argv[2]) if len(sys.argv) > 2 else 6.0)
    elif sys.argv[1] == "design":
        t = np.array([10, 20, 30, 40, 60, 90, 120])
        print("duration [min]:", t.tolist())
        for T in KAOHSIUNG_HORNER:
            print(f"{T} yr i [mm/h]:", np.round(design_intensity(t, T), 1).tolist(),
                  f"| C*i(60 min) = {design_rate(T):.1f} mm/h")
    elif sys.argv[1] == "gaemi":
        # python event.py gaemi [hours] [tide_m|tide.csv] [sewer_mm_h] [10min|hourly]
        a = [x if x.endswith(".csv") else float(x) for x in sys.argv[2:5]]
        gaemi(*a, rain_data=sys.argv[5] if len(sys.argv) > 5 else "10min")
    elif sys.argv[1] == "event":
        # python event.py event <name> <sewer_mm_h> [tide_m] [bw]   (hours from events/events.json)
        gaemi(None, float(sys.argv[4]) if len(sys.argv) > 4 else 0.6, float(sys.argv[3]), event=sys.argv[2],
              backwater="bw" in sys.argv[5:])
    elif sys.argv[1] == "plot":
        replot(sys.argv[2])
    elif sys.argv[1] == "score":
        for tag in sys.argv[2:]:
            score(tag)
            replot(tag)
    elif sys.argv[1] == "table":
        table(sys.argv[2:])
        table(sys.argv[2:], "compare_centre_cell")
