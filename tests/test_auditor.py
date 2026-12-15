"""Tests for accounting identity checks, subtotals, growth rates, ratios, and anomalies."""

from __future__ import annotations

from decimal import Decimal

from fin_table_check.auditor import AuditConfig, audit_tables
from fin_table_check.parser import parse_markdown

FULL_FILING_MD = """
## Consolidated Balance Sheets
*(in millions)*

| Line Item | 2024 | 2023 |
| --- | ---: | ---: |
| Current assets: | | |
|   Cash and cash equivalents | $700 | $500 |
|   Accounts receivable | 300 | 250 |
|   Inventory | 200 | 150 |
| **Total current assets** | **1,200** | **900** |
| Non-current assets: | | |
|   Property, plant and equipment | 1,800 | 1,600 |
| **Total non-current assets** | **1,800** | **1,600** |
| **Total assets** | **$3,000** | **$2,500** |
| Current liabilities: | | |
|   Accounts payable | 400 | 350 |
|   Short-term debt | 200 | 150 |
| **Total current liabilities** | **600** | **500** |
| Non-current liabilities: | | |
|   Long-term debt | 900 | 800 |
| **Total non-current liabilities** | **900** | **800** |
| **Total liabilities** | **1,500** | **1,300** |
| **Total stockholders' equity** | **1,500** | **1,200** |
| **Total liabilities and stockholders' equity** | **$3,000** | **$2,500** |

## Consolidated Statements of Operations
*(in millions)*

| Line Item | 2024 | 2023 |
| --- | ---: | ---: |
| Revenue | $2,000 | $1,600 |
| Cost of revenue | 800 | 720 |
| Gross profit | 1,200 | 880 |
| Operating expenses: | | |
|   Research and development | 300 | 250 |
|   Selling, general and administrative | 400 | 330 |
| Total operating expenses | 700 | 580 |
| Operating income | 500 | 300 |
| Income before tax | 450 | 260 |
| Income tax expense | 90 | 52 |
| Net income | $360 | $208 |

## Consolidated Statements of Cash Flows
*(in millions)*

| Line Item | 2024 | 2023 |
| --- | ---: | ---: |
| Operating cash flow | $500 | $380 |
| Capital expenditures | (150) | (100) |
| Investing cash flow | (200) | (140) |
| Financing cash flow | (100) | (90) |
| Net change in cash | 200 | 150 |
| Beginning cash | 500 | 350 |
| Ending cash | $700 | $500 |
"""


def test_full_three_statement_filing_passes_all_identities_and_computes_ratios() -> None:
    tables = parse_markdown(FULL_FILING_MD)
    assert len(tables) == 3

    report = audit_tables(tables, source="sample_10k.md")
    assert report.passed is True
    assert report.summary.checks_failed == 0
    assert report.summary.checks_total >= 18

    # Verify cross-table cash tie-out ran and passed
    cross_checks = [c for c in report.checks if c.category == "cross_table"]
    assert len(cross_checks) == 2
    assert all(c.passed for c in cross_checks)

    # Check key FY2024 ratios
    fy24_ratios = {r.name: r.value for r in report.ratios if r.period == "FY2024"}
    assert fy24_ratios["current_ratio"] == Decimal("2.0000")  # 1200 / 600
    assert fy24_ratios["quick_ratio"] == Decimal("1.6667")  # (1200 - 200) / 600
    assert fy24_ratios["debt_to_equity"] == Decimal("0.7333")  # (200 + 900) / 1500
    assert fy24_ratios["gross_margin"] == Decimal("0.6000")  # 1200 / 2000
    assert fy24_ratios["operating_margin"] == Decimal("0.2500")  # 500 / 2000
    assert fy24_ratios["net_margin"] == Decimal("0.1800")  # 360 / 2000
    assert fy24_ratios["return_on_assets"] == Decimal("0.1200")  # 360 / 3000
    assert fy24_ratios["return_on_equity"] == Decimal("0.2400")  # 360 / 1500
    assert fy24_ratios["free_cash_flow"] == Decimal("350")  # 500 - 150

    # Verify YoY growth is chronologically ordered 2023 -> 2024 even though columns are 2024 | 2023
    rev_growth = [g for g in report.growth if g.canonical_key == "revenue"]
    assert len(rev_growth) == 1
    assert rev_growth[0].from_period == "2023"
    assert rev_growth[0].to_period == "2024"
    assert rev_growth[0].period_type == "YoY"
    assert rev_growth[0].delta == Decimal("400")
    assert rev_growth[0].pct_change == Decimal("0.2500")


def test_balance_sheet_imbalance_fails_audit_and_emits_anomaly() -> None:
    broken_bs = """
    ## Balance Sheet
    | Item | 2024 |
    | --- | ---: |
    | Total current assets | 400 |
    | Total non-current assets | 600 |
    | Total assets | 1,050 |
    | Total liabilities | 600 |
    | Total stockholders' equity | 400 |
    """
    tables = parse_markdown(broken_bs)
    report = audit_tables(tables, config=AuditConfig(tolerance=Decimal("0")))
    assert report.passed is False
    assert report.summary.checks_failed >= 2
    assert any(
        a.code == "IDENTITY_CHECK_FAILED" and a.severity == "error" for a in report.anomalies
    )


def test_subtotal_mismatch_detected_on_generic_table() -> None:
    segment_md = """
    ## Revenue by Region
    | Region | Q1 2024 | Q2 2024 |
    | --- | ---: | ---: |
    | North America | 500 | 550 |
    | EMEA | 300 | 320 |
    | APAC | 200 | 230 |
    | Total revenue | 1,000 | 1,150 |
    """
    tables = parse_markdown(segment_md)
    report = audit_tables(tables, config=AuditConfig(tolerance=Decimal("0")))
    assert report.passed is False

    sub_checks = {c.period: c for c in report.checks if c.category == "subtotal"}
    assert sub_checks["Q1 2024"].passed is True
    assert sub_checks["Q2 2024"].passed is False
    assert sub_checks["Q2 2024"].expected == Decimal("1100")
    assert sub_checks["Q2 2024"].actual == Decimal("1150")

    # Verify QoQ growth type detection
    na_growth = [g for g in report.growth if g.label == "North America"][0]
    assert na_growth.period_type == "QoQ"
    assert na_growth.pct_change == Decimal("0.1000")


def test_cash_flow_fx_effect_and_ending_cash_mismatch() -> None:
    cf_md = """
    ## Statement of Cash Flows
    | Item | 2024 |
    | --- | ---: |
    | Operating cash flow | 500 |
    | Investing cash flow | (200) |
    | Financing cash flow | (100) |
    | Effect of exchange rate changes on cash | (20) |
    | Net change in cash | 180 |
    | Beginning cash | 400 |
    | Ending cash | 590 |
    """
    tables = parse_markdown(cf_md)
    report = audit_tables(tables, config=AuditConfig(tolerance=Decimal("0")))
    assert report.passed is False
    checks_by_id = {c.check_id.split(":")[1]: c for c in report.checks}
    assert checks_by_id["cf_net_change"].passed is True
    assert checks_by_id["cf_ending_cash"].passed is False
    assert checks_by_id["cf_ending_cash"].difference == Decimal("10")


def test_ratio_and_financial_anomalies_flagged() -> None:
    distressed_md = """
    ## Balance Sheet
    | Item | 2024 |
    | --- | ---: |
    | Total current assets | 400 |
    | Total non-current assets | 600 |
    | Total assets | 1,000 |
    | Total current liabilities | 800 |
    | Total non-current liabilities | 400 |
    | Total liabilities | 1,200 |
    | Total stockholders' equity | (200) |

    ## Income Statement
    | Item | 2024 |
    | --- | ---: |
    | Revenue | 1,000 |
    | Cost of revenue | 1,100 |
    | Gross profit | (100) |
    | Net income | 50 |

    ## Cash Flow Statement
    | Item | 2024 |
    | --- | ---: |
    | Operating cash flow | (150) |
    """
    tables = parse_markdown(distressed_md)
    report = audit_tables(tables)
    codes = {a.code for a in report.anomalies}
    assert "NEGATIVE_EQUITY" in codes
    assert "LOW_CURRENT_RATIO" in codes
    assert "NEGATIVE_DEBT_TO_EQUITY" in codes
    assert "NEGATIVE_GROSS_MARGIN" in codes
    assert "CASH_EARNINGS_DIVERGENCE" in codes
