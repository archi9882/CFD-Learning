"""Tests for the gateway scripts. Run: pytest -q gateway/

A gate that cannot fail protects nothing. Each test feeds a known good case and a
known bad case to a gate and checks that the gate tells them apart.
"""
import json

import pytest

import check_hygiene
import check_numbers


@pytest.fixture
def readme(tmp_path):
    (tmp_path / "r.json").write_text(json.dumps(
        {"a": 0.09351, "loss": 0.003245, "psi": -0.1033247,
         "runs": [{"tag": "x", "v": 15.2}, {"tag": "y", "v": 34.49}]}))
    return str(tmp_path / "README.md")


@pytest.mark.parametrize("key, shown", [
    ("a", "9.4%"), ("a", "0.094"), ("loss", "3.2e-3"), ("psi", "−0.10332"),
    ("psi", "-0.1033"), ("runs[tag=y].v", "34"), ("runs[0].v", "15"),
])
def test_marker_passes(readme, key, shown):
    assert check_numbers.check_marker(readme, "r.json", key, shown) is None


@pytest.mark.parametrize("key, shown", [
    ("a", "9.3%"), ("loss", "3.3e-3"), ("psi", "0.10332"), ("runs[tag=y].v", "35"),
    ("missing", "1"), ("runs[tag=z].v", "1"), ("a", "n/a"),
])
def test_marker_fails(readme, key, shown):
    assert check_numbers.check_marker(readme, "r.json", key, shown) is not None


def test_unmarked_numbers_are_found(tmp_path):
    p = tmp_path / "README.md"
    p.write_text("marked <!--m:r.json:a-->9.4%\nunmarked 17.0% and 2.1e-3\nplain 129 grid\n")
    hits = check_hygiene.unmarked_numbers(str(p))
    assert [n for n, _ in hits] == [2]


def test_docstring_rule(tmp_path):
    good, bad = tmp_path / "good.py", tmp_path / "bad.py"
    good.write_text('#!/usr/bin/env python\n"""Doc."""\nx = 1\n')
    bad.write_text("import os\n")
    assert check_hygiene.has_docstring(str(good))
    assert not check_hygiene.has_docstring(str(bad))


def test_test_names_finds_functions_and_methods():
    import check_tests
    src = ("def test_a():\n    pass\n"
           "def helper():\n    pass\n"
           "class TestB:\n    def test_c(self):\n        pass\n    def setup(self):\n        pass\n")
    assert check_tests.test_names(src) == {"test_a", "TestB.test_c"}


def test_protected_files_read_from_codeowners(tmp_path):
    import run_tests
    p = tmp_path / "CODEOWNERS"
    p.write_text("# comment\n/gateway/  @x\n/projects/a/test_a.py  @x\nconftest.py @x\n")
    assert run_tests.protected_files(str(p)) == {"projects/a/test_a.py"}


@pytest.mark.parametrize("entry, ok", [
    ({"op": "le", "key": "m", "limit": 1e-12}, True),
    ({"op": "le", "key": "big", "limit": 1e-12}, False),
    ({"op": "all_le", "key": "ms", "limit": 1e-12}, True),
    ({"op": "all_between", "key": "orders", "lo": 0.7, "hi": 1.3}, False),
    ({"op": "between", "key": "level", "range_key": "ref"}, True),
    ({"op": "between", "key": "level", "lo": 175.2, "hi": 176}, False),
    ({"op": "rel", "key": "level", "expect": 174.8, "tol": 1e-6}, True),
    ({"op": "rel", "key": "level", "expect": 174.9, "tol": 1e-6}, False),
])
def test_golden_ops(tmp_path, entry, ok):
    import check_golden
    (tmp_path / "r.json").write_text(json.dumps(
        {"m": 3e-16, "big": 1e-9, "ms": [0.0, -2e-19], "orders": [0.96, 0.41],
         "level": 174.8, "ref": [174.6, 175.1]}))
    entry = {"file": "r.json", **entry}
    assert check_golden.check_entry(str(tmp_path), entry, {})[0] is ok
