"""Extract CWA 10-min rain records (Civil IoT history, history.colife.org.tw) for chosen stations,
and compare with the Raingel hourly archive.
Time stamps in the official files are local time (UTC+8); this is an assumption checked below.
Usage: python -I extract_rain.py ZIPDIR RAINGEL_CSV OUT_CSV"""
import sys, csv, zipfile, glob, io, os, collections
from datetime import datetime, timedelta
zipdir, rg_csv, out = sys.argv[1:4]
rg = {}; ids = set()
for r in csv.DictReader(open(rg_csv)):
    ids.add(r['station_id_or_cell'])
    if r['value'] != '':
        t = datetime.strptime(r['time_utc'][:19], '%Y-%m-%dT%H:%M:%S') + timedelta(hours=8)
        rg[(r['station_id_or_cell'], t)] = float(r['value'])
rows = {}
for z in sorted(glob.glob(os.path.join(zipdir, '*.zip'))):
    zf = zipfile.ZipFile(z)
    for n in zf.namelist():
        for r in csv.DictReader(io.TextIOWrapper(zf.open(n), encoding='utf-8-sig')):
            if r['StationId'] in ids:
                rows[(r['StationId'], r.get('DateTime') or r['phenomenonTime'])] = r
with open(out, 'w', newline='') as fh:
    w = csv.writer(fh)
    w.writerow(['source', 'station_id', 'station_name', 'lon', 'lat', 'time_local', 'time_utc', 'past10min_mm', 'past1hr_mm'])
    for (s, t), r in sorted(rows.items()):
        tu = (datetime.strptime(t, '%Y-%m-%d %H:%M:%S') - timedelta(hours=8)).strftime('%Y-%m-%dT%H:%M:%SZ')
        w.writerow(['CWA_rain_via_CivilIoT_history_colife', s, r['StationName'], r['StationLongitude'], r['StationLatitude'], t, tu, r['Past10Min'], r['Past1hr']])
print('records', len(rows), 'stations', len({k[0] for k in rows}))
# compare Past1hr at HH:00 with Raingel hour-ending value
for shift_name, shift in [('Raingel hour ending at HH:00', 0), ('Raingel hour starting at HH:00', 1)]:
    m = d = 0; ex = []
    for (s, t), v in rg.items():
        k = (s, (t + timedelta(hours=shift)).strftime('%Y-%m-%d %H:%M:%S'))
        if k in rows:
            try: o = float(rows[k]['Past1hr'])
            except ValueError: continue
            if o < 0: continue
            m += 1
            if abs(o - v) > 0.05: d += 1; ex.append((k, o, v))
    print(f'{shift_name}: matched {m}, differences > 0.05 mm: {d}', ex[:4])
# 10-min sum check and event totals (local 07-23 00:10 .. 07-27 00:00)
tot = collections.Counter(); mx10 = collections.Counter(); bad = collections.Counter()
for (s, t), r in rows.items():
    if '2024-07-23 00:10:00' <= t <= '2024-07-27 00:00:00':
        try: v = float(r['Past10Min'])
        except ValueError: bad[s] += 1; continue
        if v < 0: bad[s] += 1; continue
        tot[s] += v; mx10[s] = max(mx10[s], v)
cnt = collections.Counter(k[0] for k in rows if '2024-07-23 00:10:00' <= k[1] <= '2024-07-27 00:00:00')
for s in ['C0V700', 'C0V490', 'C0V690', '467441']:
    print(s, 'records', cnt[s], 'of 576', 'sum Past10Min 07-23..26', round(tot[s], 1), 'max 10 min', mx10[s], 'invalid', bad[s])
