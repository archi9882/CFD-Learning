"""Gate B: run every test file in its own pytest process. Protected files run first.

Why one process per file: pytest runs all tests of one call in one Python process.
A new, unreviewed test could monkeypatch a solver function, and a protected test that
runs later in the same process would then test the patched code. A separate process
for each file stops this.

Why protected files first: a new test could also write to files on disk. The
protected tests (the ones listed in .github/CODEOWNERS) run before any new test can.

Each file runs from its own folder, because the project scripts use relative paths.

Usage: python gateway/run_tests.py
"""
import glob
import os
import subprocess
import sys


def protected_files(codeowners=".github/CODEOWNERS"):
    paths = set()
    with open(codeowners, encoding="utf-8") as f:
        for line in f:
            parts = line.split()
            if parts and parts[0].rsplit("/", 1)[-1].startswith("test_") and parts[0].endswith(".py"):
                paths.add(parts[0].lstrip("/"))
    return paths


def main():
    files = sorted(glob.glob("projects/*/test_*.py") + glob.glob("projects/*/tests/**/test_*.py",
                                                                  recursive=True))
    guarded = protected_files()
    order = [f for f in files if f in guarded] + [f for f in files if f not in guarded]
    failed = []
    for path in order:
        tag = "protected" if path in guarded else "new"
        print(f"::group::{path} ({tag})", flush=True)
        folder, name = os.path.split(path)
        code = subprocess.run([sys.executable, "-m", "pytest", "-q", name], cwd=folder,
                              env={**os.environ, "MPLBACKEND": "Agg"}).returncode
        print("::endgroup::", flush=True)
        if code != 0:
            failed.append(path)
            print(f"::error::{path} failed", flush=True)
    print(f"gate B: {len(order)} test files, {len(guarded & set(files))} protected, "
          f"{len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
