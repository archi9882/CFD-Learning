"""Compare official Civil IoT history records with kiang/cit_water snapshots.
Tests two time-zone readings of the official time stamp (UTC+8 or UTC).
Usage: python -I compare_kiang.py OFFICIAL_CSV KIANG_CSV"""
import sys, csv, collections
from datetime import datetime, timedelta
off = {}
for r in csv.DictReader(open(sys.argv[1])):
    off[(r['station_code'], r['timestamp_as_given'])] = float(r['depth_cm'])
kg = {}
for r in csv.DictReader(open(sys.argv[2])):
    t = datetime.strptime(r['time_utc'][:19], '%Y-%m-%dT%H:%M:%S')
    kg[(r['station_code'], t)] = float(r['depth_cm'])
for name, shift in [('official = UTC+8', 8), ('official = UTC', 0)]:
    match = diff = 0; ex = []
    for (c, t), v in kg.items():
        k = (c, (t + timedelta(hours=shift)).strftime('%Y-%m-%d %H:%M:%S'))
        if k in off:
            match += 1
            if abs(off[k] - v) > 1e-6: diff += 1; ex.append((k, off[k], v))
    print(f'{name}: kiang obs {len(kg)}, matched {match}, value differences {diff}', ex[:3])
# peaks per station, official, event window local 07-23..07-26 (assume UTC+8)
pk = collections.defaultdict(lambda: (-1, ''))
n = collections.Counter()
for (c, t), v in off.items():
    n[c] += 1
    if v > pk[c][0]: pk[c] = (v, t)
kp = collections.defaultdict(float)
for (c, t), v in kg.items(): kp[c] = max(kp[c], v)
print('station  official_n  official_peak(time as given)  kiang_peak')
for c, (v, t) in sorted(pk.items(), key=lambda x: -x[1][0]):
    print(c, n[c], v, t, kp.get(c))
