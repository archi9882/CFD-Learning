"""Join rain events with box flood-sensor records. Usage: python event_sensors.py RAIN_EVENTS_CSV BOX_IDS_CSV FLOOD_CSV... > out.csv
Window: event start - 6 h to event end + 24 h (local time). Sensor counted 'wet' if peak >= 10 cm."""
import sys, csv, datetime as dt
ev = list(csv.DictReader(open(sys.argv[1])))
inbox = {r['code'] for r in csv.DictReader(open(sys.argv[2])) if r['in_box'] == '1'}
rec = {}
for f in sys.argv[3:]:
    for r in csv.DictReader(open(f)):
        if r['code'] not in inbox: continue
        try: v = float(r['depth_cm'])
        except: continue
        rec.setdefault(r['code'], []).append((dt.datetime.fromisoformat(r['timestamp_as_given'][:19]), v))
w = csv.writer(sys.stdout)
w.writerow(['start_local', 'box_total_mm', 'box_max1h_mm', 'hours_gt20', 'sensors_reporting', 'sensors_ge10cm', 'sensors_ge30cm', 'max_depth_cm', 'max_station', 'n_records'])
for e in ev:
    t0 = dt.datetime.fromisoformat(e['start_local']) - dt.timedelta(hours=6)
    t1 = dt.datetime.fromisoformat(e['end_local']) + dt.timedelta(hours=24)
    peaks, n = {}, 0
    for c, lst in rec.items():
        vals = [v for t, v in lst if t0 <= t <= t1 and 0 <= v < 500]
        if vals: peaks[c] = max(vals); n += len(vals)
    if not any(t0.year == t.year for lst in rec.values() for t, _ in lst[:1]): 
        if not peaks: continue
    mx = max(peaks.items(), key=lambda kv: kv[1]) if peaks else ('', '')
    w.writerow([e['start_local'], e['box_total_mm'], e['box_max1h_mm'], e['hours_gt20'], len(peaks),
                sum(v >= 10 for v in peaks.values()), sum(v >= 30 for v in peaks.values()), mx[1], mx[0][-6:], n])
