import json
import zipfile

from manuscript_numbers.cli import main
from manuscript_numbers.core import (Report, audit, check_cis, check_percentages,
                                     check_stale, check_totals, load_source, matches,
                                     read_manuscript)


def statuses(report, kind=None):
    return [c.status for c in report.checks if kind is None or c.kind == kind]


def test_percentage_pass_and_fail():
    r = Report("x")
    check_percentages("19/102 (18.6%) and 1/3 (50.0%) and 45 of 90 (50%)", r)
    assert statuses(r) == ["PASS", "CHECK", "PASS"]


def test_ci_linear_midpoint_se_p():
    r = Report("x")
    check_cis("-0.47 (95% CI -0.83 to -0.10), p=0.01", r)
    assert statuses(r) == ["PASS"]
    assert "SE" in r.checks[0].detail


def test_ci_estimate_outside_and_bad_p():
    r = Report("x")
    check_cis("0.50 (95% CI -0.83 to -0.10) and -0.47 (95% CI -0.83 to -0.10), p=0.90", r)
    assert statuses(r) == ["CHECK", "CHECK"]


def test_ci_ratio_log_scale():
    r = Report("x")
    check_cis("OR 1.24 (95% CI 1.02 to 1.51)", r)
    assert statuses(r) == ["PASS"]
    assert "log midpoint" in r.checks[0].detail


def test_matches_rounding_and_tolerance():
    assert matches(-0.4657, "-0.47")
    assert matches(677, "677")
    assert not matches(-0.4657, "-0.45")
    assert matches(100.4, "100", abs_tol=0.5)
    assert matches(1004, "1,000", rel_tol=0.01)


def test_totals():
    r = Report("x")
    check_totals({"totals": [{"label": "arms", "parts": [340, 337], "total": 677},
                             {"label": "bad", "parts": [1, 2], "total": 4}]}, r)
    assert statuses(r) == ["PASS", "CHECK"]


def test_stale():
    r = Report("x")
    check_stale("old value -0.45 remains", ["-0.45", "-0.99"], r)
    assert statuses(r) == ["CHECK", "PASS"]


def test_load_source_csv_and_json(tmp_path):
    csv_file = tmp_path / "s.csv"
    csv_file.write_text("key,value,parts,total\na,1.5,,\nt,,1;2,3\n")
    src = load_source(csv_file)
    assert src["values"] == {"a": 1.5}
    assert src["totals"][0]["total"] == 3.0
    json_file = tmp_path / "s.json"
    json_file.write_text(json.dumps({"a": 2}))
    assert load_source(json_file)["values"] == {"a": 2}


def test_docx_reading(tmp_path):
    docx = tmp_path / "m.docx"
    xml = ('<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/'
           'wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Value 19/102 (18.6%)'
           '</w:t></w:r></w:p></w:body></w:document>')
    with zipfile.ZipFile(docx, "w") as z:
        z.writestr("word/document.xml", xml)
    assert "19/102" in read_manuscript(docx)


def test_audit_end_to_end(tmp_path):
    ms = tmp_path / "m.md"
    ms.write_text("# T\n\n## Abstract\n\nPooled -0.47 (95% CI -0.83 to -0.10), 677 participants.\n\n"
                  "## Results\n\nPooled -0.47 (95% CI -0.83 to -0.10) in 677 participants; "
                  "19/102 (18.6%).\n")
    src = tmp_path / "s.json"
    src.write_text(json.dumps({"values": {"pooled": -0.4657, "n": 677},
                               "totals": [{"label": "arms", "parts": [340, 337], "total": 677}],
                               "stale": ["-0.45"]}))
    report = audit(ms, source_path=src)
    assert report.flagged == 0, report.to_markdown()
    assert report.passed >= 6


def test_consistency_flags_abstract_only(tmp_path):
    ms = tmp_path / "m.md"
    ms.write_text("## Abstract\n\nEffect was 0.99 in 500 people.\n\n## Results\n\nEffect was 0.50.\n")
    report = audit(ms)
    assert "CHECK" in statuses(report, "consistency")


def test_cli_exit_codes_and_json(tmp_path, capsys):
    ms = tmp_path / "m.md"
    ms.write_text("1/3 (50.0%)\n")
    assert main(["audit", str(ms), "--no-consistency"]) == 1
    assert main(["audit", str(ms), "--no-consistency", "--no-fail", "--format", "json"]) == 0
    out = capsys.readouterr().out
    assert '"check": 1' in out
