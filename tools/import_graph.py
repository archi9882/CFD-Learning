"""Module graph of one project: which local module imports which.

Rule: an edge A --> B means that A.py imports B.py, and both files are in the project folder.
Test files (test_*.py) and library imports are left out.

The project ARCHITECTURE.md holds a copy of the graph between two markers:
    <!-- import-graph:start -->
    <!-- import-graph:end -->
The check mode compares that copy with the code. A difference prints a warning and exits 0.
So a stale document does not block a pull request, but the reviewer sees it.

Usage (from the repository root):
    python tools/import_graph.py print projects/flood-sim    # print the Mermaid block
    python tools/import_graph.py write projects/flood-sim    # update ARCHITECTURE.md
    python tools/import_graph.py check projects/flood-sim    # warn if ARCHITECTURE.md is stale
"""
import ast
import glob
import os
import re
import sys

START, END = "<!-- import-graph:start -->", "<!-- import-graph:end -->"


def modules(folder):
    files = glob.glob(os.path.join(folder, "*.py"))
    return sorted(os.path.basename(f)[:-3] for f in files if not os.path.basename(f).startswith("test_"))


def imports(path, local):
    tree = ast.parse(open(path, encoding="utf-8").read())
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {a.name.split(".")[0] for a in node.names}
        if isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module.split(".")[0])
    return sorted(found & set(local))


def graph(folder):
    local = modules(folder)
    lines = ["```mermaid", "graph LR"]
    for m in local:
        deps = imports(os.path.join(folder, m + ".py"), local)
        lines += [f"    {m} --> {d}" for d in deps if d != m]
        if not deps:
            lines.append(f"    {m}")
    lines.append("```")
    return "\n".join(lines)


def block(text):
    m = re.search(re.escape(START) + r"\n(.*?)\n" + re.escape(END), text, re.S)
    return m.group(1) if m else None


def main(mode, folder):
    doc = os.path.join(folder, "ARCHITECTURE.md")
    new = graph(folder)
    if mode == "print":
        print(new)
        return
    text = open(doc, encoding="utf-8").read()
    if mode == "write":
        text = re.sub(re.escape(START) + r".*?" + re.escape(END), f"{START}\n{new}\n{END}", text, flags=re.S)
        open(doc, "w", encoding="utf-8").write(text)
        return
    if block(text) != new:
        print(f"::warning file={doc}::Module graph is stale. Run: python tools/import_graph.py write {folder}")
        return
    print(f"{doc}: module graph agrees with the code.")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2].rstrip("/"))
