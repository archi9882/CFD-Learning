"""Compare kiang/cit_water snapshots with live Civil IoT STA observations for the same datastreams.
Usage: python -I compare_live.py GITDIR STATIONS_CSV OUTDIR"""
import sys, json, subprocess, csv, re, urllib.request, os
git, stations, outdir = sys.argv[1:4]
ds = {}
for r in csv.DictReader(open(stations)):
    m = re.search(r'STA Datastream (\d+)', r['name'])
    if m and 'flood_depth' in r['name']: ds[r['station_id']] = int(m.group(1))
# live STA
live = {}
for code, n in ds.items():
    url = f'https://sta.colife.org.tw/STA_WaterResource_v2/v1.0/Datastreams({n})/Observations?$top=500&$select=phenomenonTime,result&$orderby=phenomenonTime%20desc'
    d = json.load(urllib.request.urlopen(url, timeout=60))
    json.dump(d, open(os.path.join(outdir, f'sta_{code}.json'), 'w'))
    for o in d['value']:
        live[(code, o['phenomenonTime'].replace('.000Z', 'Z'))] = float(o['result'])
# kiang snapshots, last 224 commits
commits = subprocess.run(['git', '-C', git, 'log', 'refs/remotes/latest', '--since=2026-12-27 00:00', '--format=%H'], capture_output=True, text=True, check=True).stdout.split()
snap = {}
for h in commits:
    d = json.loads(subprocess.run(['git', '-C', git, 'show', f'{h}:docs/iot_water.json'], capture_output=True, check=True).stdout)
    for f in d['features']:
        p = f['properties']; c = p.get('stationCode', '')
        if c in ds: snap[(c, p['phenomenonTime'].replace('.000Z', 'Z'))] = float(p['result'])
common = sorted(set(live) & set(snap))
diff = [k for k in common if abs(live[k] - snap[k]) > 1e-9]
lt = [k[1] for k in live]; st = [k[1] for k in snap]
print('datastreams', len(ds), 'live obs', len(live), min(lt), max(lt))
print('kiang snapshot obs', len(snap), min(st), max(st))
print('matched (station,time)', len(common), 'value differences', len(diff))
only_snap = [k for k in snap if k not in live and min(lt) <= k[1] <= max(lt)]
print('kiang obs inside live window but absent from live', len(only_snap), only_snap[:5])
for k in diff[:10]: print('DIFF', k, live[k], snap[k])
nz = [k for k in common if live[k] != 0]
print('matched nonzero values', len(nz))
