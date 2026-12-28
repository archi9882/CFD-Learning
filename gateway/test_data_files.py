"""Test for gate A rule 4: data tables in an 'events' folder do not count as changed lines.

Run: pytest -q gateway/
"""
from check_hygiene import is_data_file


def test_data_files_do_not_count_as_lines():
    assert is_data_file("projects/flood-sim/events/kaemi/rain.csv")
    assert not is_data_file("projects/flood-sim/results/metrics.csv")
    assert not is_data_file("projects/flood-sim/events/kaemi/extract.py")
    assert not is_data_file("events.csv")
