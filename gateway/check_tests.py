"""Gate A rule: tests only grow. No existing test function may disappear.

An agent may add tests without review. A change to a protected test file needs
Archi's review (CODEOWNERS). This script catches the other way to weaken the gate:
delete or rename a test function, or delete a whole test file.

It reads every test_*.py file on the base ref and on HEAD, and lists the functions
whose names start with "test". A name on the base and not on HEAD fails the gate.

Usage: python gateway/check_tests.py BASE_REF
"""
import ast
import subprocess
import sys


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def is_test_file(path):
    name = path.rsplit("/", 1)[-1]
    return name.startswith("test_") and name.endswith(".py")


def test_names(source):
    """Return the names of test functions, as 'Class.name' for methods."""
    names = set()
    for node in ast.parse(source).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
            names.add(node.name)
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith("test"):
                    names.add(f"{node.name}.{item.name}")
    return names


def tests_at(ref):
    """Map 'path::name' for every test function in the tree at ref."""
    found = set()
    for path in git("ls-tree", "-r", "--name-only", ref).split():
        if is_test_file(path):
            for name in test_names(git("show", f"{ref}:{path}")):
                found.add(f"{path}::{name}")
    return found


def main(base):
    merge_base = git("merge-base", base, "HEAD").strip()
    before, after = tests_at(merge_base), tests_at("HEAD")
    lost = sorted(before - after)
    for t in lost:
        print(f"::error::test removed or renamed: {t}")
    print(f"tests only grow: {len(before)} before, {len(after)} after, {len(lost)} removed")
    return 1 if lost else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
