"""Extract box flood-sensor records from Civil IoT daily zips (history.colife.org.tw).
Usage: python -I extract_box.py BOX_IDS_TXT ZIPDIR OUT_CSV"""
import sys, csv, zipfile, glob, io, os
ids = {}
for line in open(sys.argv[1]):
    p = [s.strip() for s in line.split('|')]
    ids[p[1]] = (p[2], p[3], p[7], p[8], p[0])
rows = []
for z in sorted(glob.glob(os.path.join(sys.argv[2], '*.zip'))):
    zf = zipfile.ZipFile(z)
    for n in zf.namelist():
        for r in csv.DictReader(io.TextIOWrapper(zf.open(n), encoding='utf-8-sig')):
            if r['station_id'] in ids and r['PQ_name'] == '淹水深度':
                rows.append((r['station_id'], r['timestamp'], r['value']))
rows = sorted(set(rows))
with open(sys.argv[3], 'w', newline='') as fh:
    w = csv.writer(fh)
    w.writerow(['source', 'station_id', 'station_code', 'station_name', 'twd97_x', 'twd97_y', 'in_box', 'timestamp_as_given', 'depth_cm'])
    for sid, t, v in rows:
        c, nm, x, y, inb = ids[sid]
        w.writerow(['CivilIoT_history_colife_flood_2024', sid, c, nm, x, y, inb, t, v])
print('rows', len(rows), 'stations', len({r[0] for r in rows}))
