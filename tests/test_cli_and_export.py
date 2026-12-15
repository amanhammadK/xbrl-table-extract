"""Tests for CLI subcommands, exit codes, and JSON/CSV/text exporters."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import pytest

from fin_table_check.cli import main

VALID_MD = """
## Consolidated Balance Sheets
*(in millions)*

| Line Item | FY2024 | FY2023 |
| --- | ---: | ---: |
| Total current assets | $1,000 | $900 |
| Total non-current assets | 2,000 | 1,900 |
| Total assets | 3,000 | 2,800 |
| Total current liabilities | 500 | 450 |
| Total non-current liabilities | 1,000 | 950 |
| Total liabilities | 1,500 | 1,400 |
| Total stockholders' equity | 1,500 | 1,400 |
"""

BROKEN_MD = """
## Balance Sheet
| Line Item | FY2024 |
| --- | ---: |
| Total assets | 1,000 |
| Total liabilities | 600 |
| Total stockholders' equity | 300 |
"""


def test_cli_extract_json_and_csv_layouts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = tmp_path / "filing.md"
    src.write_text(VALID_MD, encoding="utf-8")

    rc = main(["extract", str(src), "--format", "json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert len(payload["tables"]) == 1
    assert payload["tables"][0]["statement_type"] == "balance_sheet"
    assert payload["tables"][0]["scale_label"] == "millions"

    rc = main(["extract", str(src), "--format", "csv", "--csv-layout", "long"])
    assert rc == 0
    long_rows = list(csv.DictReader(io.StringIO(capsys.readouterr().out)))
    assert len(long_rows) == 14
    assert long_rows[0]["currency"] == "USD"

    rc = main(["extract", str(src), "--format", "csv", "--csv-layout", "wide"])
    assert rc == 0
    wide_rows = list(csv.DictReader(io.StringIO(capsys.readouterr().out)))
    assert len(wide_rows) == 7
    assert "FY2024" in wide_rows[0] and "FY2023" in wide_rows[0]


def test_cli_audit_pass_and_fail_exit_codes(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    good = tmp_path / "good.md"
    good.write_text(VALID_MD, encoding="utf-8")
    rc = main(["audit", str(good), "--format", "json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["passed"] is True
    assert out["summary"]["checks_failed"] == 0

    bad = tmp_path / "bad.md"
    bad.write_text(BROKEN_MD, encoding="utf-8")
    rc = main(["audit", str(bad), "--tolerance", "0"])
    assert rc == 1
    text = capsys.readouterr().out
    assert "Audit Result: FAIL" in text
    assert "IDENTITY_CHECK_FAILED" in text


def test_cli_ratios_growth_and_output_file(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    src = tmp_path / "filing.md"
    src.write_text(VALID_MD, encoding="utf-8")
    out_csv = tmp_path / "ratios.csv"

    rc = main(["ratios", str(src), "--format", "csv", "--output", str(out_csv)])
    assert rc == 0
    assert out_csv.is_file()
    rows = list(csv.DictReader(io.StringIO(out_csv.read_text(encoding="utf-8"))))
    assert any(r["name"] == "current_ratio" and r["value"] == "2" for r in rows)

    rc = main(["growth", str(src), "--format", "json"])
    assert rc == 0
    growth_payload = json.loads(capsys.readouterr().out)
    assert len(growth_payload["growth"]) == 7
    assert growth_payload["growth"][0]["period_type"] == "YoY"


def test_cli_error_exit_codes_for_missing_file_and_empty_doc(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    rc_missing = main(["audit", str(tmp_path / "does_not_exist.html")])
    assert rc_missing == 2
    assert "not found" in capsys.readouterr().err.lower()

    empty = tmp_path / "empty.md"
    empty.write_text("# Nothing here\nJust prose.\n", encoding="utf-8")
    rc_empty = main(["extract", str(empty)])
    assert rc_empty == 2
    assert "no financial tables" in capsys.readouterr().err.lower()


def test_cli_reads_from_stdin(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(VALID_MD))
    rc = main(["extract", "-", "--format", "text"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Consolidated Balance Sheets" in out
    assert "3000" in out
