"""Extract box flood-depth records from one Civil IoT yearly archive (tgz or zip of daily zips).
Usage: python -I extract_year.py BOX_IDS_CSV ARCHIVE OUT_CSV"""
import sys, csv, io, tarfile, zipfile
ids = {r['station_id']: r['code'] for r in csv.DictReader(open(sys.argv[1]))}
arc, out = sys.argv[2], sys.argv[3]
pat = __import__('re').compile('|'.join(ids))
def filt(raw):
    lines = raw.decode('utf-8-sig', 'replace').splitlines()
    keep = [lines[0]] + [l for l in lines[1:] if pat.search(l)]
    return csv.DictReader(keep)
def inner(data):
    zf = zipfile.ZipFile(io.BytesIO(data))
    for n in zf.namelist():
        if n.lower().endswith('.csv'):
            yield from filt(zf.read(n))
def members():
    if arc.endswith('.tgz'):
        with tarfile.open(arc, 'r|gz') as tf:
            for m in tf:
                if m.isfile() and m.name.endswith('.zip'):
                    yield m.name, tf.extractfile(m).read()
    else:
        zf = zipfile.ZipFile(arc)
        for n in zf.namelist():
            if n.endswith('.zip'):
                yield n, zf.read(n)
            elif n.lower().endswith('.csv'):
                yield n, None
rows, nz, keys = set(), 0, None
for name, data in members():
    if data is None:
        it = filt(zipfile.ZipFile(arc).read(name))
    else:
        nz += 1
        it = inner(data)
    for r in it:
        r = {k.strip().strip('"'): v for k, v in r.items() if k}
        if keys is None: keys = list(r); print('columns', keys)
        if r.get('station_id') in ids and r.get('PQ_name', '淹水深度') == '淹水深度':
            rows.add((ids[r['station_id']], r['timestamp'], r['value']))
with open(out, 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow(['code', 'timestamp_as_given', 'depth_cm'])
    w.writerows(sorted(rows))
print('inner zips', nz, 'rows', len(rows), 'stations', len({r[0] for r in rows}))
