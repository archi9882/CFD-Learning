"""Scan a project folder and return the facts that the code states. No code runs.

Facts:
    modules   each *.py file, subfolders too (tests apart); the name is the path without .py: first docstring line, top-level functions
              (name, line, first docstring line), local imports, calls into other local
              modules, file paths that the module reads or writes
    tests     each test_*.py file and the local modules that it imports
    pipeline  the python lines of run_all.sh, in order, with their trailing comment

Path rule: a string that starts with results/, figures/, inputs/, events/ or golden/ is a
file path. An f-string field becomes "*". The path is a write if the string is an argument
of savez, savez_compressed, savefig, or of open() with a mode that has "w", or if it starts
with figures/ (a figure is an output, also when a helper function gets the path); else a read.

Usage: python tools/archmap/scan.py projects/flood-sim   # prints JSON
"""
import ast
import glob
import json
import os
import re
import sys

PREFIX = ("results/", "figures/", "inputs/", "events/", "golden/")
WRITERS = {"savez", "savez_compressed", "savefig", "save"}


def first_line(doc):
    return (doc or "").strip().split("\n")[0]


def text_of(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "*" for v in node.values)
    return None


def call_name(call):
    f = call.func
    return f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")


def is_write(call):
    name = call_name(call)
    if name in WRITERS:
        return True
    if name != "open":
        return False
    modes = [text_of(a) for a in call.args[1:2]] + [text_of(k.value) for k in call.keywords if k.arg == "mode"]
    return any(m and "w" in m for m in modes)


def paths(tree):
    reads, writes = set(), set()
    seen = set()
    for call in [n for n in ast.walk(tree) if isinstance(n, ast.Call)]:
        for arg in call.args + [k.value for k in call.keywords]:
            p = text_of(arg)
            if not p or not p.startswith(PREFIX):
                continue
            seen.add(id(arg))
            (writes if is_write(call) or p.startswith("figures/") else reads).add(p)
    for node in ast.walk(tree):
        p = text_of(node)
        if p and p.startswith(PREFIX) and id(node) not in seen and "/" in p.rstrip("/"):
            reads.add(p)
    reads -= writes
    every = reads | writes
    reads = {r for r in reads if not any(o != r and o.startswith(r) for o in every)}   # drop fragments
    return sorted(reads), sorted(writes)


def module_facts(path, local):
    tree = ast.parse(open(path, encoding="utf-8").read())
    imports, calls = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports |= {a.name.split(".")[0] for a in node.names}
        if isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module.split(".")[0])
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in local:
            calls.add(f"{node.value.id}.{node.attr}")
    funcs = [{"name": n.name, "line": n.lineno, "doc": first_line(ast.get_docstring(n))}
             for n in tree.body if isinstance(n, ast.FunctionDef)]
    reads, writes = paths(tree)
    return {"doc": first_line(ast.get_docstring(tree)), "functions": funcs,
            "imports": sorted(imports & local), "calls": sorted(calls), "reads": reads, "writes": writes}


def pipeline(folder):
    path = os.path.join(folder, "run_all.sh")
    if not os.path.exists(path):
        return []
    steps = []
    for line in open(path, encoding="utf-8"):
        m = re.match(r"\s*python (?:-m pytest -q )?(\S+\.py)\s*([^#]*)#?\s*(.*)", line)
        if m:
            steps.append({"script": m.group(1)[:-3], "args": m.group(2).strip(), "note": m.group(3).strip()})
    return steps


def scan(folder):
    files = sorted(glob.glob(os.path.join(folder, "**", "*.py"), recursive=True))
    names = [os.path.relpath(f, folder)[:-3].replace(os.sep, "/") for f in files]
    local = set(names)
    mods = {n: module_facts(f, local) for n, f in zip(names, files) if not os.path.basename(n).startswith("test_")}
    tests = {n: module_facts(f, local)["imports"] for n, f in zip(names, files) if os.path.basename(n).startswith("test_")}
    return {"folder": folder, "modules": mods, "tests": tests, "pipeline": pipeline(folder)}


if __name__ == "__main__":
    print(json.dumps(scan(sys.argv[1].rstrip("/")), indent=1))
