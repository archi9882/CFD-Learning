"""Build the input and observation files of the calibration and validation events.

For each event in EVENTS this script writes events/<name>/ with the same files as events/kaemi/:
    cwa_rain10min_colife_official.csv   14 CWA gauges, rain [mm] in the 10 min that end at time_utc
    flood_depth_colife_official_box.csv Civil IoT flood sensors, depth above road [cm]
and one line per event in events/events.json (t0_utc and run hours).

Sources (history.colife.org.tw, Open Government Data License 1.0):
    rain   daily zips /氣象/中央氣象署_雨量站/YYYYMM/rain_YYYYMMDD.zip  (colife_history.py get)
    flood  yearly archives of /水資源/水利署（與縣市政府合建）_淹水感測器/, cut to the 21 sensors
           of flood_sensors_box.csv by extract_year.py (one CSV per year: code, timestamp, depth)
Time stamps in both sources are local time (UTC+8) (checked for 2024-07, events/kaemi/DATA_SOURCES.md).

Two rain file formats:
    2024 and 2025: StationId, DateTime or phenomenonTime, Past10Min, Past1hr (as for Gaemi).
    2023: station_id, obsTime, MIN_10 (10 min rain), RAIN (1 h rain). -998 means "no rain in this
          window" (the dry rows show -998 for MIN_10 to HOUR_6 and 0 for HOUR_12 and longer).
          So -998 is read as 0 when HOUR_24 >= 0, else as missing. This is my reading, not a
          documented rule. Missing rows stay missing (the model leaves them out of the weights).

Run window rule (fixed before any model run; it gives the Gaemi window exactly):
    peak = hour of the highest box-mean hourly rain (C0V700 and C0V490, hour-ending stamp)
    t0   = max(rain start - 2 h, peak - 14 h);  t_end = min(rain end + 6 h, peak + 6 h)
    The rain start, end and peak come from events/inventory/rain_events.csv.

Usage (from projects/flood-sim/):
    python events/build_events.py RAIN_ZIP_DIR FLOOD_YEAR_DIR   # FLOOD_YEAR_DIR holds flood_YYYY.csv
"""
import csv
import datetime as dtm
import glob
import io
import json
import os
import sys
import zipfile

# name: (role, local rain start, local peak hour, local rain end) from events/inventory/rain_events.csv
EVENTS = {
    "kaemi":      ("calibration", "2024-07-23 17:00", "2024-07-25 10:00", "2024-07-27 13:00"),
    "ev20250706": ("calibration", "2025-07-06 03:00", "2025-07-07 01:00", "2025-07-07 23:00"),
    "krathon":    ("validation_flood", "2024-09-30 18:00", "2024-10-03 15:00", "2024-10-03 19:00"),
    "ev20250826": ("validation_flood", "2025-08-26 17:00", "2025-08-26 18:00", "2025-08-26 20:00"),
    "ev20230915": ("validation_flood", "2023-09-15 18:00", "2023-09-15 19:00", "2023-09-15 20:00"),
    "ev20230604": ("validation_dry", "2023-06-04 14:00", "2023-06-04 22:00", "2023-06-05 00:00"),
    "ev20240707": ("validation_dry", "2024-07-07 18:00", "2024-07-07 18:00", "2024-07-07 21:00"),
    "ev20241115": ("validation_dry", "2024-11-15 20:00", "2024-11-16 02:00", "2024-11-16 16:00"),
}
LOCAL = dtm.timedelta(hours=8)
HERE = os.path.dirname(os.path.abspath(__file__))


def window(start, peak, end):
    p = lambda s: dtm.datetime.fromisoformat(s)
    t0 = max(p(start) - dtm.timedelta(hours=2), p(peak) - dtm.timedelta(hours=14))
    t1 = min(p(end) + dtm.timedelta(hours=6), p(peak) + dtm.timedelta(hours=6))
    return t0, t1


def gauges():
    """The 14 gauges of the Gaemi file: {id: (name, lon, lat)}."""
    g = {}
    for r in csv.DictReader(open(os.path.join(HERE, "kaemi", "cwa_rain10min_colife_official.csv"), encoding="utf-8")):
        g.setdefault(r["station_id"], (r["station_name"], r["lon"], r["lat"]))
    return g


def num(s):
    try:
        return float(s)
    except ValueError:
        return None


def read_rain(zip_dir, day, g):
    """Records {(station, local time): (past10min, past1hr)} of one day; None = missing."""
    out = {}
    for z in glob.glob(os.path.join(zip_dir, f"*rain_{day}.zip")):
        zf = zipfile.ZipFile(z)
        for n in zf.namelist():
            for r in csv.DictReader(io.TextIOWrapper(zf.open(n), encoding="utf-8-sig")):
                sid = r.get("StationId") or r.get("station_id")
                if sid not in g:
                    continue
                if "MIN_10" in r:                                  # 2023 format
                    h24 = num(r["HOUR_24"])
                    fix = lambda v: (0.0 if (v == -998 and h24 is not None and h24 >= 0) else
                                     (v if v is not None and v >= 0 else None))
                    out[(sid, r["obsTime"])] = (fix(num(r["MIN_10"])), fix(num(r["RAIN"])))
                else:
                    t = r.get("DateTime") or r.get("phenomenonTime")
                    v10, v1 = num(r["Past10Min"]), num(r["Past1hr"])
                    out[(sid, t)] = (v10 if v10 is not None and v10 >= 0 else None,
                                     v1 if v1 is not None and v1 >= 0 else None)
    return out


def main(zip_dir, flood_dir):
    from pyproj import Transformer
    tr = Transformer.from_crs(4326, 3826, always_xy=True)
    g = gauges()
    box = list(csv.DictReader(open(os.path.join(HERE, "flood_sensors_box.csv"), encoding="utf-8")))
    meta = {}
    for b in box:
        x, y = tr.transform(float(b["lon"]), float(b["lat"]))
        meta[b["code"]] = (b["station_id"], b["name"], round(x), round(y), b["in_box"])
    index = {}
    for name, (role, start, peak, end) in EVENTS.items():
        t0, t1 = window(start, peak, end)
        index[name] = {"role": role, "rain_start_local": start, "rain_peak_local": peak,
                       "rain_end_local": end, "t0_local": t0.isoformat(sep=" "),
                       "t0_utc": (t0 - LOCAL).isoformat() + "Z",
                       "hours": (t1 - t0).total_seconds() / 3600.0}
        if name == "kaemi":
            continue                                               # files already in events/kaemi/
        d = os.path.join(HERE, name)
        os.makedirs(d, exist_ok=True)
        lo, hi = t0 - dtm.timedelta(hours=24), t1 + dtm.timedelta(hours=24)
        rec = {}
        day = lo.date()
        while day <= hi.date():
            rec.update(read_rain(zip_dir, day.strftime("%Y%m%d"), g))
            day += dtm.timedelta(days=1)
        with open(os.path.join(d, "cwa_rain10min_colife_official.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["source", "station_id", "station_name", "lon", "lat", "time_local", "time_utc",
                        "past10min_mm", "past1hr_mm"])
            n = 0
            for (sid, t), (v10, v1) in sorted(rec.items()):
                tl = dtm.datetime.fromisoformat(t)
                if not (lo <= tl <= hi) or tl.minute % 10:
                    continue
                nm, lon, lat = g[sid]
                w.writerow(["CWA_rain_via_CivilIoT_history_colife", sid, nm, lon, lat, t,
                            (tl - LOCAL).strftime("%Y-%m-%dT%H:%M:%SZ"),
                            "" if v10 is None else v10, "" if v1 is None else v1])
                n += 1
        rows = []
        for r in csv.DictReader(open(os.path.join(flood_dir, f"flood_{t0.year}.csv"), encoding="utf-8")):
            tl = dtm.datetime.fromisoformat(r["timestamp_as_given"][:19])
            if lo <= tl <= hi and r["code"] in meta:
                rows.append((r["code"], tl, r["depth_cm"]))
        with open(os.path.join(d, "flood_depth_colife_official_box.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["source", "station_id", "station_code", "station_name", "twd97_x", "twd97_y",
                        "in_box", "time_local", "time_utc", "depth_cm"])
            for code, tl, v in sorted(rows):
                sid, nm, x, y, inb = meta[code]
                w.writerow([f"CivilIoT_history_colife_flood_{t0.year}", sid, code, nm, x, y, inb,
                            tl.isoformat(sep=" "), (tl - LOCAL).strftime("%Y-%m-%dT%H:%M:%SZ"), v])
        print(f"{name}: t0 {index[name]['t0_local']} local, {index[name]['hours']:g} h, rain records {n}, "
              f"rain stations {len({k[0] for k in rec})}, flood records {len(rows)}, "
              f"flood sensors {len({r[0] for r in rows})}")
    with open(os.path.join(HERE, "events.json"), "w", encoding="utf-8") as f:
        f.write("{\n" + ",\n".join(f' "{k}": {json.dumps(v, ensure_ascii=False)}' for k, v in index.items()) + "\n}\n")


if __name__ == "__main__":
    main(*sys.argv[1:3])
