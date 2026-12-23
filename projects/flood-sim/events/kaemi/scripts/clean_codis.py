"""Clean third-party CODIS hourly CSVs (Raingel/historical_weather) to UTC CSV.
Assumption: timestamp = local time (UTC+8), Precp = rain in the hour ENDING at timestamp.
Usage: python -I clean_codis.py RAWDIR STA_META_CSV OUT_CSV"""
import sys, glob, os, csv
import pandas as pd
raw, meta, out = sys.argv[1:4]
m = pd.read_csv(meta, dtype=str).set_index('name')
rows = []; summ = []
for f in sorted(glob.glob(os.path.join(raw, '*_2024.csv'))):
    sid = os.path.basename(f).split('_')[0]
    d = pd.read_csv(f, dtype=str, encoding='utf-8-sig'); d = d.rename(columns={d.columns[0]: 't'})
    d['t'] = pd.to_datetime(d['t'])
    w = d[(d.t > '2024-07-22 00:00') & (d.t <= '2024-07-28 00:00')].copy()
    nonnum = sorted(set(w.Precp.dropna()) - {x for x in w.Precp.dropna() if x.replace('.', '', 1).isdigit()})
    w['raw'] = pd.to_numeric(w.Precp, errors='coerce')
    # CODIS codes (interpretation is a guess from context): -9.8 = trace (T, duration>0) -> 0; other negatives = missing
    w['flag'] = ''
    w.loc[w.raw == -9.8, 'flag'] = 'trace_T_set_0'
    w.loc[(w.raw < 0) & (w.raw != -9.8), 'flag'] = 'missing_code_' + w.Precp
    w.loc[w.raw.isna(), 'flag'] = 'missing'
    w['v'] = w.raw.where(w.raw >= 0); w.loc[w.raw == -9.8, 'v'] = 0.0
    dup = int(w.t.duplicated().sum()); n = len(w)
    lon, lat = m.loc[sid, 'lon'], m.loc[sid, 'lat']
    for t, v, fl in zip(w.t, w.v, w.flag):
        rows.append(['CWA_CODIS_via_github_Raingel_historical_weather@e3eb84a', sid, lon, lat,
                     (t - pd.Timedelta(hours=8)).strftime('%Y-%m-%dT%H:%M:%SZ'), '' if pd.isna(v) else v, 'mm/h (hour ending)', fl])
    ev = w[(w.t > '2024-07-23 00:00') & (w.t <= '2024-07-27 00:00')]
    summ.append((sid, m.loc[sid, 'stationName'], n, dup, int(w.v.isna().sum()), nonnum, round(ev.v.sum(), 1), ev.v.max(),
                 ev.t[ev.v.idxmax()] if ev.v.notna().any() else None, round(w.v.sum(), 1)))
with open(out, 'w', newline='') as fh:
    c = csv.writer(fh); c.writerow(['source', 'station_id_or_cell', 'lon', 'lat', 'time_utc', 'value', 'unit', 'flag']); c.writerows(rows)
print('sid name n_rows dup n_nan nonnum total_0723-0726_local max_1h time_of_max(local) total_0722-0727')
for s in summ: print(*s)
