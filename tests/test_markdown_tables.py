import json

import pytest

from manuscript_numbers.cli import main
from manuscript_numbers.core import audit


INCONSISTENT = """# Office supplies

| Item | Red | Blue | Total |
| --- | ---: | :---: | --- |
| Pens | 2 | 3 | 6 |
| Books | 1 | 4 | 5 |
| Total | 4 | 7 | 11 |
"""

CONSISTENT = """Item | Red | Blue | Sum
--- | --- | --- | ---
Stock | 1,000.10 | 0.20 | 1,000.30
Removal | -0.10 | +0.10 | 0.00
Sum | 1,000.00 | 0.30 | 1,000.30
"""


def _check(tmp_path, text, suffix=".md"):
    path = tmp_path / f"supplies{suffix}"
    path.write_text(text, encoding="utf-8")
    return [c for c in audit(path, consistency=False).checks if c.kind == "table-total"]


def test_flags_row_and_column_totals_without_source_data(tmp_path):
    results = _check(tmp_path, INCONSISTENT)
    assert len(results) == 5
    flags = {(c.label, c.location) for c in results if c.status == "CHECK"}
    assert flags == {("row Pens", "line 5"), ("column Red", "line 7")}


def test_signed_grouped_decimals_in_table_without_outer_pipes(tmp_path):
    results = _check(tmp_path, CONSISTENT)
    assert len(results) == 5
    assert all(c.status == "PASS" for c in results)


def test_unusable_cells_do_not_count_as_zero(tmp_path):
    text = """| Item | Red | Blue | Total |
| --- | --- | --- | --- |
| Pens | 1 | n/a | 9 |
| Total | 1 | 2 | not stated |
"""
    results = _check(tmp_path, text)
    assert [(c.label, c.status) for c in results] == [("column Red", "PASS")]


@pytest.mark.parametrize("fence", ["```", "~~~~"])
def test_fenced_example_is_ignored_but_next_table_is_checked(tmp_path, fence):
    text = f"{fence}markdown\n{INCONSISTENT}{fence}\n\n{INCONSISTENT}"
    results = _check(tmp_path, text)
    assert len(results) == 5
    assert [c.location for c in results if c.label == "row Pens"] == ["line 15"]


def test_plain_text_is_not_implicitly_a_markdown_table(tmp_path):
    assert _check(tmp_path, INCONSISTENT, ".txt") == []


def test_skips_ragged_table_instead_of_checking_a_partial_total(tmp_path):
    ragged = "| Tape | 0 | 10 |\n"
    text = INCONSISTENT.replace("| Total | 4", ragged + "| Total | 4")
    assert _check(tmp_path, text) == []


def test_skips_escaped_pipe_cells_instead_of_shifting_columns(tmp_path):
    text = INCONSISTENT.replace("Pens", r"Pens \| pencils")
    assert _check(tmp_path, text) == []


def test_table_without_explicit_total_is_not_checked(tmp_path):
    text = CONSISTENT.replace("Sum", "Notes")
    assert _check(tmp_path, text) == []


def test_decimal_sum_does_not_round_large_integer_part(tmp_path):
    text = """| Item | A | B | Total |
| --- | --- | --- | --- |
| Stock | 9,007,199,254,740,992 | 0.01 | 9,007,199,254,740,992.01 |
"""
    results = _check(tmp_path, text)
    assert [(c.label, c.status) for c in results] == [("row Stock", "PASS")]


def test_cli_table_mismatch_exits_one_and_reports_location(tmp_path, capsys):
    path = tmp_path / "supplies.markdown"
    path.write_text(INCONSISTENT, encoding="utf-8")
    assert main(["audit", str(path), "--no-consistency", "--format", "json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["summary"] == {"pass": 3, "check": 2}
    assert [c["location"] for c in report["checks"] if c["status"] == "CHECK"] == [
        "line 5", "line 7",
    ]
