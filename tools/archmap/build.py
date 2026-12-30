"""Build one HTML page from the code of a project and its archmap.json.

The code gives the facts (scan.py). archmap.json gives what the code cannot say: layers, the
data flow, decisions and the error history. The build compares the two and stops with exit 1 if:
    - a module of the project is in no layer,
    - a layer lists a module that does not exist,
    - a flow step names a function that does not exist.

The calibration and validation status comes from results/calval_*.json, not from archmap.json.

Usage (from the repository root): python tools/archmap/build.py projects/flood-sim out.html
"""
import json
import os
import sys

from scan import scan


def check(spec, facts):
    mods = facts["modules"]
    listed = {m for layer in spec["layers"] for m in layer["modules"]}
    errors = [f"module in no layer: {m}" for m in sorted(set(mods) - listed)]
    errors += [f"layer lists a missing module: {m}" for m in sorted(listed - set(mods))]
    for step in spec["flow"]:
        mod, fn = step["fn"].rsplit(".", 1)
        if fn not in {f["name"] for f in mods.get(mod, {}).get("functions", [])}:
            errors.append(f"flow names a missing function: {step['fn']}")
    return errors


def status(folder):
    def load(name):
        with open(os.path.join(folder, "results", name), encoding="utf-8") as f:
            return json.load(f)
    cal, val = load("calval_calibration.json"), load("calval_validation.json")
    best = cal["best_each_event_mm_h"]
    wrong = [v["street"]["model_flooded"] for v in val["events"].values() if v["role"] == "no flood"]
    return (f"驗證{'通過' if val['validation_pass'] else '失敗'}：淹水事件通過 {val['flood_events_passed']}/3，"
            f"無淹水事件通過 {val['dry_events_passed']}/3。校準 q_s = {cal['q_s_calibrated_mm_h']:g} mm/h。"
            f"各事件單獨最佳值 {' 和 '.join(f'{v:g}' for v in best.values())} mm/h。"
            f"無淹水事件中模型仍淹 {min(wrong)} 到 {max(wrong)} 個感測器。")


def main(folder, out):
    with open(os.path.join(folder, "archmap.json"), encoding="utf-8") as f:
        spec = json.load(f)
    facts = scan(folder)
    errors = check(spec, facts)
    if errors:
        sys.exit("\n".join(errors))
    data = json.dumps({"spec": spec, "facts": facts, "status": status(folder)}, ensure_ascii=False)
    here = os.path.dirname(__file__)
    page, figures = [open(os.path.join(here, n), encoding="utf-8").read() for n in ("page.html", "figures.js")]
    page = page.replace("/*FIGURES*/", figures)
    with open(out, "w", encoding="utf-8") as f:
        f.write(page.replace("/*DATA*/null", data.replace("</", "<\\/")))
    print(f"{out}: {len(facts['modules'])} modules, all on the map.")


if __name__ == "__main__":
    main(sys.argv[1].rstrip("/"), sys.argv[2])
