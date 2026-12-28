"""Gate A: repository hygiene checks for a pull request.

The gate fails when one of these rules is broken:
  1. A changed file is a large array (.npz, .npy, .h5, .ckpt) or is bigger than 5 MB.
  2. A changed Python file does not start with a docstring.
  3. The pull request does not change HANDOFF.md.
  4. The pull request changes more than 800 lines of text (binary files do not count).
     Data tables do not count either: a .csv file inside an "events" folder (measured input
     and validation data, for example projects/flood-sim/events/kaemi/). Rule 1 still limits
     their size. Reason: a data file is checked by its source record (DATA_SOURCES.md), not
     by line review, and one event file can have more than 10000 lines.

The gate also prints warnings. A warning does not fail the gate.
  - A README line has a percentage or a number in scientific notation without a
    gate C marker. Gate C does not check such numbers.

Usage: python gateway/check_hygiene.py BASE_REF
BASE_REF is the git ref of the target branch, for example origin/main.
"""
import os
import re
import subprocess
import sys

MAX_BYTES = 5 * 1024 * 1024
MAX_LINES = 800
BLOCKED_EXT = (".npz", ".npy", ".h5", ".ckpt")
UNMARKED = re.compile(r"(?<![\w.])[−-]?\d+(?:\.\d+)?(?:%|e[−-]?\d+)")
MARKER = re.compile(r"<!--m:[^>]*-->\s*[−-]?\d+(?:\.\d+)?(?:%|e[−-]?\d+)?")


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def changed_files(base):
    """Return (status, path) pairs for files that differ from the merge base."""
    out = git("diff", "--name-status", "--no-renames", f"{base}...HEAD")
    pairs = []
    for line in out.splitlines():
        status, path = line.split("\t", 1)
        pairs.append((status, path))
    return pairs


def has_docstring(path):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    stripped = text.lstrip()
    if stripped.startswith("#!"):
        stripped = stripped.split("\n", 1)[1].lstrip() if "\n" in stripped else ""
    return stripped.startswith('"""') or stripped.startswith("'''")


def is_data_file(path):
    """True for a data table that rule 4 does not count: a .csv file inside an 'events' folder."""
    parts = path.replace("\\", "/").split("/")
    return path.lower().endswith(".csv") and "events" in parts[:-1]


def text_lines_changed(base):
    """Sum of added and deleted lines. git prints '-' for binary files. Data files do not count."""
    total = 0
    for line in git("diff", "--numstat", "--no-renames", f"{base}...HEAD").splitlines():
        added, deleted, path = line.split("\t", 2)
        if added != "-" and not is_data_file(path):
            total += int(added) + int(deleted)
    return total


def unmarked_numbers(path):
    """Return (line number, text) for README numbers that gate C does not check."""
    hits = []
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            rest = MARKER.sub("", line)
            if UNMARKED.search(rest):
                hits.append((i, line.strip()))
    return hits


def main(base):
    errors, warnings = [], []
    files = changed_files(base)
    paths = [p for s, p in files]

    for status, path in files:
        if status == "D":
            continue
        if path.endswith(BLOCKED_EXT):
            errors.append(f"{path}: large array files stay out of git (see .gitignore)")
        elif os.path.getsize(path) > MAX_BYTES:
            errors.append(f"{path}: file is bigger than {MAX_BYTES // 2**20} MB")
        if path.endswith(".py") and not has_docstring(path):
            errors.append(f"{path}: the script must start with a docstring")
        if os.path.basename(path) == "README.md":
            for n, text in unmarked_numbers(path):
                warnings.append(f"{path}:{n}: number without a gate C marker: {text[:80]}")

    if "HANDOFF.md" not in paths:
        errors.append("HANDOFF.md: the pull request must update the handoff file")

    n_lines = text_lines_changed(base)
    if n_lines > MAX_LINES:
        errors.append(f"pull request changes {n_lines} lines; the limit is {MAX_LINES}. Split it.")

    for w in warnings:
        print(f"::warning::{w}")
    for e in errors:
        print(f"::error::{e}")
    print(f"gate A: {len(files)} files, {n_lines} text lines, "
          f"{len(errors)} errors, {len(warnings)} warnings")
    return 1 if errors else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
