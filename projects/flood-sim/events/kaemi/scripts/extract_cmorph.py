"""Extract CMORPH CDR 8km/30min over the box. Value = rain depth in the 30-min interval (mm) = rate(mm/h)*0.5.
time_utc = interval start. Usage: python -I extract_cmorph.py RAWDIR OUT_CSV"""
import sys, glob, csv, numpy as np, netCDF4 as N, datetime as dt
raw, out = sys.argv[1:3]
LON = (120.265, 120.313); LAT = (22.617, 22.662)
rows = []; series = {}
for f in sorted(glob.glob(raw + '/CMORPH_V1.0_ADJ_8km-30min_*.nc')):
    d = N.Dataset(f); d.set_auto_maskandscale(True)
    lb = d['lon_bounds'][:]; ab = d['lat_bounds'][:]
    ix = np.where((lb[:, 1] > LON[0]) & (lb[:, 0] < LON[1]))[0]; iy = np.where((ab[:, 1] > LAT[0]) & (ab[:, 0] < LAT[1]))[0]
    wx = np.minimum(lb[ix, 1], LON[1]) - np.maximum(lb[ix, 0], LON[0]); wy = np.minimum(ab[iy, 1], LAT[1]) - np.maximum(ab[iy, 0], LAT[0])
    W = np.outer(wy, wx); W /= W.sum()
    for k, t in enumerate(d['time'][:]):
        ts = dt.datetime.fromtimestamp(int(t), dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        blk = d['cmorph'][k, iy[0]:iy[-1] + 1, ix[0]:ix[-1] + 1]
        for a, j in enumerate(iy):
            for b, i in enumerate(ix):
                v = blk[a, b]; v = '' if np.ma.is_masked(v) else round(float(v) * 0.5, 3)
                rows.append(['NOAA_CMORPH_CDR_v1.0_8km_30min', f'cell_lat{d["lat"][j]:.4f}_lon{d["lon"][i]:.4f}', round(float(d['lon'][i]), 4), round(float(d['lat'][j]), 4), ts, v, 'mm per 30min'])
        bm = float((blk.filled(np.nan) * W).sum()) * 0.5 if not np.ma.is_masked(blk) or not blk.mask.any() else np.nan
        rows.append(['NOAA_CMORPH_CDR_v1.0_8km_30min', 'box_overlap_weighted_mean', 120.289, 22.6395, ts, round(bm, 3), 'mm per 30min'])
        series[ts] = bm
with open(out, 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow(['source', 'station_id_or_cell', 'lon', 'lat', 'time_utc', 'value', 'unit']); w.writerows(rows)
print('cells lon', ix.size, 'lat', iy.size, 'weights', np.round(W, 3).tolist())
ts = sorted(series); v = np.array([series[t] for t in ts])
sel = [(t >= '2024-07-22T16') and (t < '2024-07-26T16') for t in ts]   # local 07-23 00:00 .. 07-27 00:00
print('box mean total local 07-23..07-26 (mm):', round(np.nansum(v[sel]), 1), 'n_nan', int(np.isnan(v).sum()))
hr = v.reshape(-1, 2).sum(1); print('max hourly (mm):', round(hr.max(), 1), 'at', ts[2 * hr.argmax()])
