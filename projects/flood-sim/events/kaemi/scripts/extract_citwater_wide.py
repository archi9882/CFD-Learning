"""Extract flood-depth time series in the box from kiang/cit_water git snapshots (10-min snapshots of
Civil IoT STA latest observation per flood sensor). Usage: python -I extract_citwater.py GITDIR COMMITS_TXT OUT_CSV"""
import sys, json, subprocess, csv, collections
git, commits, out = sys.argv[1:4]
LON = (120.27, 120.335); LAT = (22.61, 22.668)  # coarse prefilter; exact TM2 box later
obs = {}; meta = {}
for line in open(commits):
    h, ct = line.split()
    d = json.loads(subprocess.run(['git', '-C', git, 'show', f'{h}:docs/iot_water.json'], capture_output=True, check=True).stdout)
    for f in d['features']:
        g = f.get('geometry') or {}; c = g.get('coordinates')
        if not c: continue
        lon, lat = float(c[0]), float(c[1])
        if not (LON[0] <= lon <= LON[1] and LAT[0] <= lat <= LAT[1]): continue
        p = f['properties']; sid = p['stationID']
        meta[sid] = (p.get('stationCode', ''), p.get('stationName', ''), lon, lat)
        obs[(sid, p['phenomenonTime'])] = p['result']
rows = sorted(obs.items(), key=lambda kv: (kv[0][0], kv[0][1]))
with open(out, 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow(['source', 'station_id_or_cell', 'lon', 'lat', 'time_utc', 'value', 'unit', 'station_code', 'station_name'])
    for (sid, t), v in rows:
        code, name, lon, lat = meta[sid]
        w.writerow(['CivilIoT_STA_flood_depth_via_github_kiang_cit_water', sid, lon, lat, t, v, 'cm', code, name])
per = collections.defaultdict(list)
for (sid, t), v in rows: per[sid].append((t, v))
print('stations', len(per), 'obs', len(rows))
for sid, L in sorted(per.items(), key=lambda kv: -max(float(x[1]) for x in kv[1])):
    mx = max(L, key=lambda x: float(x[1]))
    print(meta[sid][0], meta[sid][1], 'n=%d' % len(L), L[0][0], L[-1][0], 'max=%s cm at %s' % (mx[1], mx[0]))
