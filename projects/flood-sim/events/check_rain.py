"""Check the 10 min rain of each event against the hourly CODIS archive (Raingel copy).

For C0V700 and C0V490: sum Past10Min into hours (hour-ending stamp) and compare with the
CODIS hourly value. This also checks the reading of -998 in the 2023 files (build_events.py).
Usage (from projects/flood-sim/): python events/check_rain.py RAINGEL_DIR   # <ID>_<year>.csv files
"""
import collections
import csv
import datetime as dtm
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
raw = sys.argv[1]
for ev in json.load(open(os.path.join(HERE, "events.json"))):
    if ev == "kaemi":
        continue
    rows = list(csv.DictReader(open(os.path.join(HERE, ev, "cwa_rain10min_colife_official.csv"), encoding="utf-8")))
    for s in ("C0V700", "C0V490"):
        rg = {}
        for f in glob.glob(os.path.join(raw, f"{s}_*.csv")):
            for r in csv.DictReader(open(f, encoding="utf-8-sig")):
                try:
                    rg[r[list(r)[0]]] = max(float(r["Precp"]), 0.0)
                except ValueError:
                    pass
        h, miss = collections.defaultdict(float), 0
        for r in rows:
            if r["station_id"] != s:
                continue
            t = dtm.datetime.fromisoformat(r["time_local"])
            end = (t + dtm.timedelta(minutes=59)).replace(minute=0, second=0)
            if r["past10min_mm"] == "":
                miss += 1
                continue
            h[str(end)] += float(r["past10min_mm"])
        both = [k for k in h if k in rg]
        diff = [(k, round(h[k], 1), rg[k]) for k in both if abs(h[k] - rg[k]) > 1.0]
        print(f"{ev} {s}: hours {len(both)}, sum 10 min {sum(h[k] for k in both):.1f} mm, "
              f"CODIS {sum(rg[k] for k in both):.1f} mm, missing 10 min records {miss}, "
              f"hours with |diff| > 1 mm {len(diff)} {diff[:3]}")
