"""Download tool for Central Weather Administration (CWA) data: CODIS and CWA open data.

Use this tool before you search the web for CWA data again. The list of all data tools and
the hosts that they need is in docs/data_tools.md.

Sources (hosts must be on the network allowlist):
    codis.cwa.gov.tw     CODIS climate station service. Public JSON API, no key.
                         Weather stations (cwb, auto_C0, auto_C1, agr): hourly values.
                         Tide and buoy stations: the API answers with an empty body
                         (checked 2026-12-29 for 6 station IDs). The page script has the
                         ocean station list call commented out. So no tide series here.
    opendata.cwa.gov.tw  CWA open data. File API (redirects to an AWS S3 copy).
                         Key: env CWA_API_KEY, else the public demo key that data.gov.tw
                         publishes in its CWA dataset links (rate limited).

Usage (from the repository root):
    python tools/cwa.py stations <out.json>
        CODIS station list (weather stations; ID, name, lon, lat, start, end).
    python tools/cwa.py hourly <station_id> <station_type> <first_day> <last_day> <out.csv>
        CODIS hourly values, one CODIS request per day. Days in local time (UTC+8),
        format YYYY-MM-DD. station_type: cwb, auto_C0, auto_C1 or agr. The CSV keeps the
        CODIS column names; nested values are flattened as Name.Key.
    python tools/cwa.py tide-stats <station_id> <out.json>
        Tide statistics (dataset C-B0052-001) of one tide station: per year and per month,
        in m, datum as given in "Description" (TWVD2001 for the Kaohsiung station 1486).
"""
import csv
import datetime as dt
import json
import os
import sys
import time
import urllib.parse
import urllib.request

CODIS = "https://codis.cwa.gov.tw/"
OPENDATA = "https://opendata.cwa.gov.tw/fileapi/v1/opendataapi/"
DEMO_KEY = "rdec-key-123-45678-011121314"


def _get(url, data=None, timeout=120):
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers={"User-Agent": "cfd-learning/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def stations(out):
    d = json.loads(_get(CODIS + "api/station_list"))
    rows = []
    for g in d["data"]:
        for s in g["item"]:
            rows.append({"type": g["stationAttribute"], "id": s["stationID"], "name": s["stationName"],
                         "lon": s["longitude"], "lat": s["latitude"],
                         "start": s["stationStartDate"], "end": s["stationEndDate"]})
    json.dump(rows, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(f"{len(rows)} stations -> {out}")


def _flat(rec, prefix=""):
    out = {}
    for k, v in rec.items():
        if isinstance(v, dict):
            out.update(_flat(v, f"{prefix}{k}."))
        else:
            out[prefix + k] = v
    return out


def hourly(stn_id, stn_type, first, last, out):
    day = dt.date.fromisoformat(first)
    end = dt.date.fromisoformat(last)
    rows = []
    while day <= end:
        s = day.isoformat()
        d = json.loads(_get(CODIS + "api/station", {
            "date": f"{s}T00:00:00.000+08:00", "type": "report_date", "stn_ID": stn_id,
            "stn_type": stn_type, "more": "", "start": f"{s}T00:00:00", "end": f"{s}T23:59:59"}))
        if d.get("code") != 200:
            raise RuntimeError(f"CODIS {s}: {d.get('message')}")
        for blk in d["data"]:
            rows += [_flat(r) for r in blk["dts"]]
        day += dt.timedelta(days=1)
        time.sleep(1.0)                       # be polite to the service
    cols = sorted({k for r in rows for k in r}, key=lambda k: (k != "DataTime", k))
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, cols)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} rows (local time, UTC+8) -> {out}")


def tide_stats(stn_id, out):
    key = os.environ.get("CWA_API_KEY", DEMO_KEY)
    d = json.loads(_get(OPENDATA + f"C-B0052-001?Authorization={key}&format=json", timeout=300))

    def find(o):
        if isinstance(o, dict):
            if o.get("Station", {}).get("StationID") == stn_id:
                return o
            o = list(o.values())
        if isinstance(o, list):
            for v in o:
                r = find(v)
                if r:
                    return r
        return None

    st = find(d)
    if st is None:
        raise SystemExit(f"station {stn_id} is not in C-B0052-001")
    stat = st["StationObsStatistics"]
    years = stat["DataYear"]
    # Annual[0] and Monthly[0:12] are the statistics over all years; then one block per year.
    res = {"station": {k: v for k, v in st["Station"].items() if not isinstance(v, dict)},
           "source": "CWA open data C-B0052-001 (海象氣候統計), unit m",
           "sent": d["cwaopendata"]["Sent"], "years": f"{stat['StartYear']}-{stat['EndYear']}",
           "all_years": {"annual": stat["Annual"][0], "monthly": stat["Monthly"][:12]},
           "by_year": {y: {"annual": stat["Annual"][i + 1],
                           "monthly": stat["Monthly"][12 * (i + 1):12 * (i + 2)]}
                       for i, y in enumerate(years)}}
    by_year = res.pop("by_year")
    text = json.dumps(res, ensure_ascii=False, indent=1)[:-2]
    text += ',\n "by_year": {\n' + ",\n".join(
        f'  "{y}": ' + json.dumps(v, ensure_ascii=False) for y, v in by_year.items()) + "\n }\n}\n"
    with open(out, "w", encoding="utf-8") as f:
        f.write(text)        # one line for each year, so the diff stays small
    print(f"{st['Station']['StationName']} {len(years)} years -> {out}")


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "stations":
        stations(sys.argv[2])
    elif cmd == "hourly":
        hourly(*sys.argv[2:7])
    elif cmd == "tide-stats":
        tide_stats(sys.argv[2], sys.argv[3])
