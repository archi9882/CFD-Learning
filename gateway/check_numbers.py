"""Gate C: every marked number in a README must agree with a results file.

Marker syntax (an HTML comment, so it does not show on GitHub):

  <!--m:FILE:KEY-->VALUE

  FILE   path of a JSON file, relative to the folder of the README.
  KEY    dot path into the JSON. A list item is picked by a field value:
         pinn[tag=re100_w1].rel_L2  or by index: pinn[0].rel_L2
  VALUE  the number as the README prints it. Forms: 0.103, -0.10353, -0.10353 with a
         Unicode minus, 9.4% (the JSON value times 100), 6.8e-3, 34.

Rule: the JSON value, rounded to the digits that VALUE shows, must equal VALUE.
Example: JSON 0.09351 and VALUE 9.4% pass. JSON 0.003245 and VALUE 3.3e-3 fail,
because 3.245e-3 rounds to 3.2e-3.

A second rule needs BASE_REF: if a pull request changes projects/<name>/results/*.json,
it must also change projects/<name>/README.md.

Usage: python gateway/check_numbers.py [BASE_REF]
"""
import glob
import json
import os
import re
import subprocess
import sys

MARK = re.compile(r"<!--m:([^:>]+):([^>]+)-->\s*(\S*)")
NUM = re.compile(r"^([−-]?)(\d+)(?:\.(\d+))?(?:e([−-]?\d+))?(%?)")
ITEM = re.compile(r"^(\w+)\[(?:(\w+)=([^\]]+)|(\d+))\]$")


def lookup(data, key):
    """Follow a dot path such as pinn[tag=re100_w1].rel_L2 into parsed JSON."""
    for part in key.split("."):
        m = ITEM.match(part)
        if m is None:
            data = data[part]
            continue
        name, field, wanted, index = m.groups()
        items = data[name]
        if index is not None:
            data = items[int(index)]
        else:
            found = [x for x in items if str(x.get(field)) == wanted]
            if len(found) != 1:
                raise KeyError(f"{part}: {len(found)} items match, need exactly 1")
            data = found[0]
    return data


def parse_value(text):
    """Return (value, half_step, scale) for a README number, or None."""
    m = NUM.match(text)
    if m is None:
        return None
    sign, whole, frac, exp, pct = m.groups()
    frac = frac or ""
    mantissa = float(f"{whole}.{frac or 0}")
    e10 = int(exp.replace("−", "-")) if exp else 0
    value = (-1 if sign else 1) * mantissa * 10.0**e10
    half_step = 0.5 * 10.0 ** (e10 - len(frac))
    scale = 100.0 if pct else 1.0
    return value, half_step, scale


def check_marker(readme, file_rel, key, shown):
    """Return an error string, or None when the marker agrees with the JSON."""
    where = f"{readme}: <!--m:{file_rel}:{key}-->{shown}"
    parsed = parse_value(shown)
    if parsed is None:
        return f"{where}: no number after the marker"
    value, half_step, scale = parsed
    path = os.path.join(os.path.dirname(readme), file_rel)
    try:
        with open(path, encoding="utf-8") as f:
            truth = float(lookup(json.load(f), key)) * scale
    except (OSError, KeyError, IndexError, TypeError, ValueError) as exc:
        return f"{where}: cannot read the value ({exc})"
    if abs(truth - value) > half_step * (1 + 1e-9):
        return f"{where}: the results file gives {truth:.6g}"
    return None


def check_readmes(paths):
    errors, count = [], 0
    for readme in paths:
        with open(readme, encoding="utf-8") as f:
            text = f.read()
        for file_rel, key, shown in MARK.findall(text):
            count += 1
            err = check_marker(readme, file_rel, key, shown)
            if err:
                errors.append(err)
    return errors, count


def results_without_readme(base):
    out = subprocess.run(["git", "diff", "--name-only", f"{base}...HEAD"],
                         check=True, capture_output=True, text=True).stdout.split()
    errors = []
    for project in sorted({p.split("/")[1] for p in out
                           if re.match(r"projects/[^/]+/results/[^/]+\.json$", p)}):
        if f"projects/{project}/README.md" not in out:
            errors.append(f"projects/{project}: results JSON changed but README.md did not")
    return errors


def main(base=None):
    readmes = sorted(glob.glob("**/README.md", recursive=True))
    errors, count = check_readmes(readmes)
    if base:
        errors += results_without_readme(base)
    for e in errors:
        print(f"::error::{e}")
    print(f"gate C: {count} marked numbers in {len(readmes)} README files, {len(errors)} errors")
    return 1 if errors else 0


if __name__ == "__main__":
    if len(sys.argv) > 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1] if len(sys.argv) == 2 else None))
