"""Download Civil IoT history files (flood sensors, rain) from history.colife.org.tw.

Standard library only. The site is a FileGator file browser (guess from its URL pattern
"?r=/download&path=<base64>"; not verified from this cloud machine, which cannot reach it).
FileGator API used here:
    GET  ?r=/getuser                 -> session cookie and the X-CSRF-Token header
    POST ?r=/getdir   {"dir": PATH}  -> {"data": {"files": [{"type", "path", "name", "size", "time"}]}}
    GET  ?r=/download&path=BASE64(PATH)

Certificate: on 2026-12-23 the server sent the Sectigo certificate for *.colife.org.tw that
expired on 2026-11-21 (SHA-256 fingerprint in PINNED_SHA256). Normal TLS verification then
fails. --pin-expired-cert accepts only that exact certificate: the expiry date is ignored,
but the server must still present the same certificate. Use it only for these public files.

Usage:
    python colife_history.py ls /
    python colife_history.py find / --match 淹水 --match 雨量 --months 2024-07 2024-07 [--depth 4]
    python colife_history.py get /path/one.zip /path/two.zip --out data/colife
    python colife_history.py fetch / --match 淹水 --months 2024-07 2024-07 --out data/colife
Add --pin-expired-cert to any command if the certificate is still expired.

Alignment interface: read_records() turns downloaded CSV files into (station, time, value)
records; to_hourly() bins them on one hourly time axis, so flood depth and rain can be joined.
The CSV column names are not known yet. Pass them with the columns argument.
"""
import argparse
import base64
import csv
import datetime as dt
import hashlib
import http.cookiejar
import io
import json
import os
import re
import socket
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile

BASE = "https://history.colife.org.tw/"
PINNED_SHA256 = "A024490C5DD9E09DAC30EE185B24B2B551B2D75E187E1EB70B5D90E7B5BC6DD6"


def encode_path(path):
    """FileGator download parameter: standard Base64 of the UTF-8 path."""
    return base64.b64encode(path.encode("utf-8")).decode("ascii")


def download_url(path):
    return BASE + "?r=/download&path=" + urllib.parse.quote(encode_path(path), safe="")


class PinnedContext(ssl.SSLContext):
    """TLS without the CA/expiry check, but the server certificate must match PINNED_SHA256."""

    def wrap_socket(self, sock, *args, **kwargs):
        s = super().wrap_socket(sock, *args, **kwargs)
        der = s.getpeercert(binary_form=True)
        if hashlib.sha256(der).hexdigest().upper() != PINNED_SHA256:
            s.close()
            raise ssl.SSLError("server certificate does not match the pinned fingerprint")
        return s


def make_opener(pin):
    jar = http.cookiejar.CookieJar()
    handlers = [urllib.request.HTTPCookieProcessor(jar)]
    if pin:
        ctx = PinnedContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        handlers.append(urllib.request.HTTPSHandler(context=ctx))
    return urllib.request.build_opener(*handlers)


class Client:
    def __init__(self, pin=False, timeout=120):
        self.op = make_opener(pin)
        self.timeout = timeout
        r = self.op.open(BASE + "?r=/getuser", timeout=timeout)
        self.csrf = r.headers.get("X-CSRF-Token", "")
        r.read()

    def listdir(self, path):
        body = json.dumps({"dir": path}).encode()
        req = urllib.request.Request(BASE + "?r=/getdir", data=body, method="POST",
                                     headers={"Content-Type": "application/json", "X-CSRF-Token": self.csrf})
        with self.op.open(req, timeout=self.timeout) as r:
            return json.load(r)["data"]["files"]

    def walk(self, root, depth):
        """Breadth-first listing down to `depth` levels. Yields file entries."""
        level = [root]
        for _ in range(depth):
            nxt = []
            for d in level:
                for e in self.listdir(d):
                    if e["type"] == "dir":
                        nxt.append(e["path"])
                    else:
                        yield e
            level = nxt

    def download(self, path, out_dir, size=None):
        """Download one file. A partial file (.part) is resumed with an HTTP Range request."""
        os.makedirs(out_dir, exist_ok=True)
        dest = os.path.join(out_dir, path.strip("/").replace("/", "__"))
        if os.path.exists(dest) and (size is None or os.path.getsize(dest) == size):
            return dest
        part = dest + ".part"
        have = os.path.getsize(part) if os.path.exists(part) else 0
        req = urllib.request.Request(download_url(path), headers={"Range": f"bytes={have}-"} if have else {})
        with self.op.open(req, timeout=self.timeout) as r:
            mode = "ab" if (have and r.status == 206) else "wb"     # 200: server ignored Range
            with open(part, mode) as f:
                while chunk := r.read(1 << 20):
                    f.write(chunk)
        os.replace(part, dest)
        return dest


def month_tags(first, last):
    """'2024-07', '2024-08' -> regex that matches 2024-07, 202407, 2024_07 in a file path."""
    y, m = map(int, first.split("-"))
    y1, m1 = map(int, last.split("-"))
    tags = []
    while (y, m) <= (y1, m1):
        tags.append(f"{y}[-_/]?{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return re.compile("|".join(tags))


def select(entries, match, months):
    pat = month_tags(*months) if months else None
    for e in entries:
        p = e["path"]
        if match and not any(k in p for k in match):
            continue
        if pat and not pat.search(p):
            continue
        yield e


# ---- alignment interface ------------------------------------------------------------
def read_records(path, columns):
    """Yield (station, time, value) from a CSV file, or from every CSV inside a zip file.

    columns: {"station": name, "time": name, "value": name}, the CSV header names.
    Time strings are parsed with datetime.fromisoformat (ISO 8601, with or without zone).
    """
    def rows(text):
        for row in csv.DictReader(io.StringIO(text)):
            try:
                yield (row[columns["station"]], dt.datetime.fromisoformat(row[columns["time"]]),
                       float(row[columns["value"]]))
            except (KeyError, ValueError):
                continue
    if path.endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            for n in z.namelist():
                if n.lower().endswith(".csv"):
                    yield from rows(z.read(n).decode("utf-8-sig", errors="replace"))
    else:
        yield from rows(open(path, encoding="utf-8-sig", errors="replace").read())


def to_hourly(records, how="max"):
    """{station: {hour_start: value}}. how = "max" (flood depth) or "sum" (rain increments)."""
    out = {}
    for st, t, v in records:
        h = t.replace(minute=0, second=0, microsecond=0)
        d = out.setdefault(st, {})
        if h not in d:
            d[h] = v
        else:
            d[h] = max(d[h], v) if how == "max" else d[h] + v
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["ls", "find", "get", "fetch"])
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--match", action="append", default=[], help="keep paths that contain this text")
    ap.add_argument("--months", nargs=2, metavar=("FIRST", "LAST"), help="YYYY-MM YYYY-MM")
    ap.add_argument("--depth", type=int, default=4)
    ap.add_argument("--out", default="data/colife")
    ap.add_argument("--pin-expired-cert", action="store_true")
    a = ap.parse_args(argv)
    try:
        c = Client(pin=a.pin_expired_cert)
    except (ssl.SSLError, urllib.error.URLError, socket.timeout) as e:
        sys.exit(f"cannot reach {BASE}: {e}\nIf the error says the certificate expired, "
                 f"add --pin-expired-cert (see the docstring).")
    if a.cmd == "ls":
        for e in c.listdir(a.paths[0]):
            print(f"{e['type']:4s} {e.get('size', ''):>12} {e['path']}")
    elif a.cmd == "find":
        for e in select(c.walk(a.paths[0], a.depth), a.match, a.months):
            print(f"{e.get('size', ''):>12} {e['path']}")
    elif a.cmd == "get":
        for p in a.paths:
            print("saved", c.download(p, a.out))
    else:
        for e in select(c.walk(a.paths[0], a.depth), a.match, a.months):
            print("saved", c.download(e["path"], a.out, e.get("size")))


if __name__ == "__main__":
    main()
