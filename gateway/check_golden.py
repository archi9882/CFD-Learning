"""Full-run gate: compare fresh results with the golden values of each project.

Golden file: projects/<name>/golden/golden.json, a list of entries. Each entry has a class:

  invariant   A conservation law. The limit comes from round-off, not from past runs.
              op "le": |value| <= limit.  op "all_le": every item of a list.
  benchmark   An outside answer (analytic solution or published data). The limit comes
              from the uncertainty of that answer. op "between": lo <= value <= hi, or
              the range [lo, hi] read from another key ("range_key").
              op "all_between": every item of a list.
  regression  A snapshot of the last trusted run. It detects change, not error.
              op "rel": |value - expect| <= tol * |expect|.

Usage: python gateway/check_golden.py [--report FILE] [PROJECT ...]
With no PROJECT, every project that has a golden file is checked.
The report is a Markdown table of the failed entries, for the issue text.
"""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_numbers import lookup  # noqa: E402


def check_entry(project_dir, e, cache):
    """Return (ok, value_text, rule_text)."""
    path = os.path.join(project_dir, e["file"])
    if path not in cache:
        with open(path, encoding="utf-8") as f:
            cache[path] = json.load(f)
    data = cache[path]
    value = lookup(data, e["key"])
    op = e["op"]
    if op == "le":
        return abs(value) <= e["limit"], f"{value:.6g}", f"abs <= {e['limit']:g}"
    if op == "all_le":
        worst = max(abs(v) for v in value)
        return worst <= e["limit"], f"max {worst:.6g}", f"all abs <= {e['limit']:g}"
    if op == "between":
        lo, hi = lookup(data, e["range_key"]) if "range_key" in e else (e["lo"], e["hi"])
        return lo <= value <= hi, f"{value:.6g}", f"in [{lo:g}, {hi:g}]"
    if op == "all_between":
        lo, hi = e["lo"], e["hi"]
        return all(lo <= v <= hi for v in value), f"min {min(value):.6g}, max {max(value):.6g}", f"all in [{lo:g}, {hi:g}]"
    if op == "rel":
        exp = e["expect"]
        err = abs(value - exp) / abs(exp) if exp else abs(value)
        return err <= e["tol"], f"{value:.9g} (rel {err:.2g})", f"{exp:.9g} rel {e['tol']:g}"
    raise ValueError(f"unknown op {op}")


def check_project(golden_path):
    project_dir = os.path.dirname(os.path.dirname(golden_path))
    with open(golden_path, encoding="utf-8") as f:
        entries = json.load(f)["entries"]
    rows, cache = [], {}
    for e in entries:
        try:
            ok, val, rule = check_entry(project_dir, e, cache)
        except (OSError, KeyError, IndexError, TypeError, ValueError) as exc:
            ok, val, rule = False, f"cannot read ({exc})", e["op"]
        rows.append((ok, project_dir, e["cls"], f"{e['file']}:{e['key']}", rule, val))
    return rows


def main(argv):
    report = None
    if argv[:1] == ["--report"]:
        report, argv = argv[1], argv[2:]
    files = ([f"projects/{p}/golden/golden.json" for p in argv] if argv
             else sorted(glob.glob("projects/*/golden/golden.json")))
    rows = [r for f in files for r in check_project(f)]
    bad = [r for r in rows if not r[0]]
    for r in bad:
        print(f"::error::{r[1]} {r[2]} {r[3]}: got {r[5]}, need {r[4]}")
    by_class = {}
    for r in rows:
        by_class.setdefault(r[2], [0, 0])[0 if r[0] else 1] += 1
    summary = ", ".join(f"{c}: {n[0]} pass, {n[1]} fail" for c, n in sorted(by_class.items()))
    print(f"golden: {len(rows)} entries ({summary})")
    if report:
        with open(report, "w", encoding="utf-8") as f:
            f.write(f"Golden check: {len(bad)} of {len(rows)} entries failed ({summary}).\n\n")
            if bad:
                f.write("| Project | Class | Value | Need | Got |\n|---|---|---|---|---|\n")
                for r in bad:
                    f.write(f"| {r[1]} | {r[2]} | `{r[3]}` | {r[4]} | {r[5]} |\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
