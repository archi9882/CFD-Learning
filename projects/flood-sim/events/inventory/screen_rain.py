"""Screen rain events at the box gauges (Raingel CODIS hourly copies). Usage: python screen_rain.py RAWDIR"""
import sys, csv, glob, os, datetime as dt
raw = sys.argv[1]
def load(s):
    d = {}
    for f in sorted(glob.glob(os.path.join(raw, f'{s}_*.csv'))):
        for r in csv.DictReader(open(f, encoding='utf-8-sig')):
            t = r[''] if '' in r else r[list(r)[0]]
            try: p = float(r['Precp'])
            except: continue
            if p == -9.8: p = 0.0
            if p < 0: continue
            d[dt.datetime.fromisoformat(t)] = p
    return d
st = {s: load(s) for s in ['C0V700', 'C0V490', 'C0V690', '467441']}
# box mean of the two in-box gauges (missing -> other one)
times = sorted(set(st['C0V700']) | set(st['C0V490']))
box = {}
for t in times:
    v = [st[s][t] for s in ('C0V700', 'C0V490') if t in st[s]]
    box[t] = sum(v) / len(v)
# events: rain hours separated by >= 12 dry hours
ev, cur, last = [], [], None
for t in times:
    if box[t] <= 0: continue
    if last and (t - last).total_seconds() > 12 * 3600 and cur:
        ev.append(cur); cur = []
    cur.append(t); last = t
if cur: ev.append(cur)
rows = []
for e in ev:
    tot = sum(box[t] for t in e)
    mx = max(box[t] for t in e); tm = max(e, key=lambda t: box[t])
    hrs = sum(1 for t in e if box[t] > 20)
    pk = {s: max([st[s].get(t, 0) for t in e]) for s in st}
    if mx >= 30 or tot >= 130:
        rows.append((e[0], e[-1], tot, mx, tm, hrs, pk))
w = csv.writer(sys.stdout)
w.writerow(['start_local', 'end_local', 'box_total_mm', 'box_max1h_mm', 'time_max_local', 'hours_gt20', 'C0V700_max1h', 'C0V490_max1h', 'C0V690_max1h', '467441_max1h'])
for r in rows:
    w.writerow([r[0], r[1], round(r[2], 1), round(r[3], 1), r[4], r[5]] + [r[6][s] for s in st])
