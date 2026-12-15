"""Tests for HTML, inline XBRL, and Markdown financial table parsers."""

from __future__ import annotations

from decimal import Decimal

from fin_table_check.parser import detect_input_format, parse_document, parse_html, parse_markdown

EDGAR_BALANCE_SHEET_HTML = """
<html>
<body>
  <h2>Consolidated Balance Sheets</h2>
  <p>($ in millions)</p>
  <table>
    <thead>
      <tr>
        <th rowspan="2"></th>
        <th colspan="6">As of December 31,</th>
      </tr>
      <tr>
        <th colspan="3">2024</th>
        <th colspan="3">2023</th>
      </tr>
    </thead>
    <tbody>
      <tr><td colspan="7"><b>Current assets:</b></td></tr>
      <tr>
        <td style="padding-left: 16px;">Cash and cash equivalents</td>
        <td>$</td><td>1,200</td><td></td>
        <td>$</td><td>950</td><td></td>
      </tr>
      <tr>
        <td style="padding-left: 16px;">Accounts receivable, net</td>
        <td></td><td>800</td><td></td>
        <td></td><td>700</td><td></td>
      </tr>
      <tr>
        <td style="padding-left: 16px;">Inventory</td>
        <td></td><td>500</td><td></td>
        <td></td><td>450</td><td></td>
      </tr>
      <tr>
        <td><b>Total current assets</b></td>
        <td></td><td>2,500</td><td></td>
        <td></td><td>2,100</td><td></td>
      </tr>
      <tr><td colspan="7"><b>Non-current assets:</b></td></tr>
      <tr>
        <td style="padding-left: 16px;">Property, plant and equipment, net</td>
        <td></td><td>3,500</td><td></td>
        <td></td><td>3,100</td><td></td>
      </tr>
      <tr>
        <td><b>Total non-current assets</b></td>
        <td></td><td>3,500</td><td></td>
        <td></td><td>3,100</td><td></td>
      </tr>
      <tr>
        <td><b>Total assets</b></td>
        <td>$</td><td>6,000</td><td></td>
        <td>$</td><td>5,200</td><td></td>
      </tr>
      <tr><td colspan="7"><b>Liabilities and stockholders' equity:</b></td></tr>
      <tr>
        <td style="padding-left: 16px;">Total current liabilities</td>
        <td></td><td>1,250</td><td></td>
        <td></td><td>1,050</td><td></td>
      </tr>
      <tr>
        <td style="padding-left: 16px;">Long-term debt</td>
        <td></td><td>1,750</td><td></td>
        <td></td><td>1,650</td><td></td>
      </tr>
      <tr>
        <td><b>Total non-current liabilities</b></td>
        <td></td><td>1,750</td><td></td>
        <td></td><td>1,650</td><td></td>
      </tr>
      <tr>
        <td><b>Total liabilities</b></td>
        <td></td><td>3,000</td><td></td>
        <td></td><td>2,700</td><td></td>
      </tr>
      <tr>
        <td><b>Total stockholders' equity</b></td>
        <td></td><td>3,000</td><td></td>
        <td></td><td>2,500</td><td></td>
      </tr>
      <tr>
        <td><b>Total liabilities and stockholders' equity</b></td>
        <td>$</td><td>6,000</td><td></td>
        <td>$</td><td>5,200</td><td></td>
      </tr>
    </tbody>
  </table>
</body>
</html>
"""

IXBRL_INCOME_HTML = """
<html>
<body>
  <table>
    <caption>Statements of Operations</caption>
    <tr><th></th><th>FY2024</th><th>FY2023</th></tr>
    <tr>
      <td>Revenues</td>
      <td><ix:nonFraction name="us-gaap:Revenues" scale="6">5,000</ix:nonFraction></td>
      <td><ix:nonFraction name="us-gaap:Revenues" scale="6">4,200</ix:nonFraction></td>
    </tr>
    <tr>
      <td>Cost of sales</td>
      <td>
        <ix:nonFraction name="us-gaap:CostOfRevenue" scale="6" sign="-">2,000</ix:nonFraction>
      </td>
      <td>
        <ix:nonFraction name="us-gaap:CostOfRevenue" scale="6" sign="-">1,800</ix:nonFraction>
      </td>
    </tr>
    <tr>
      <td>Gross profit</td>
      <td><ix:nonFraction name="us-gaap:GrossProfit" scale="6">3,000</ix:nonFraction></td>
      <td><ix:nonFraction name="us-gaap:GrossProfit" scale="6">2,400</ix:nonFraction></td>
    </tr>
  </table>
</body>
</html>
"""

MARKDOWN_REPORT = """
# Consolidated Statements of Cash Flows

*(Amounts in thousands of USD)*

| Line Item | FY2023 | FY2024 |
| --- | ---: | ---: |
| Operating cash flow | $420 | $550 |
| Capital expenditures | (120) | (150) |
| Investing cash flow | (120) | (150) |
| Financing cash flow | (100) | (200) |
| Net change in cash | 200 | 200 |
| Beginning cash | 300 | 500 |
| Ending cash | 500 | 700 |
"""


def test_parse_edgar_html_collapses_currency_columns_and_detects_scale() -> None:
    tables = parse_html(EDGAR_BALANCE_SHEET_HTML)
    assert len(tables) == 1
    bs = tables[0]
    assert bs.statement_type == "balance_sheet"
    assert bs.currency == "USD"
    assert bs.scale_label == "millions"
    assert bs.scale_multiplier == Decimal("1000000")
    assert bs.periods == ["2024", "2023"]

    cash = bs.row_by_canonical("cash_and_equivalents")
    assert cash is not None
    assert cash.values == [Decimal("1200"), Decimal("950")]
    assert cash.indent_level == 1

    total_assets = bs.row_by_canonical("total_assets")
    assert total_assets is not None
    assert total_assets.values == [Decimal("6000"), Decimal("5200")]


def test_parse_ixbrl_preserves_tags_sign_and_apply_scale() -> None:
    tables = parse_html(IXBRL_INCOME_HTML, apply_scale=True)
    assert len(tables) == 1
    inc = tables[0]
    assert inc.statement_type == "income_statement"
    assert inc.scale_label == "millions"

    rev = inc.row_by_canonical("revenue")
    cogs = inc.row_by_canonical("cost_of_revenue")
    assert rev is not None and cogs is not None
    assert "us-gaap:Revenues" in rev.xbrl_tags
    assert rev.values == [Decimal("5000000000"), Decimal("4200000000")]
    assert cogs.values == [Decimal("-2000000000"), Decimal("-1800000000")]


def test_parse_markdown_table_extracts_currency_scale_and_negatives() -> None:
    assert detect_input_format(MARKDOWN_REPORT) == "markdown"
    tables = parse_markdown(MARKDOWN_REPORT)
    assert len(tables) == 1
    cf = tables[0]
    assert cf.statement_type == "cash_flow"
    assert cf.currency == "USD"
    assert cf.scale_label == "thousands"
    assert cf.periods == ["FY2023", "FY2024"]

    icf = cf.row_by_canonical("investing_cash_flow")
    assert icf is not None
    assert icf.values == [Decimal("-120"), Decimal("-150")]


def test_parse_markdown_ignores_code_fences_and_handles_empty_input() -> None:
    md = """
```markdown
| Fake | 2024 |
| --- | ---: |
| Assets | 100 |
```
"""
    assert parse_markdown(md) == []
    assert parse_document("") == []
    assert parse_html("<html><body><p>No tables here</p></body></html>") == []


def test_parse_html_ignores_non_numeric_layout_tables() -> None:
    html = """
    <table>
      <tr><th>Section</th><th>Notes</th></tr>
      <tr><td>Overview</td><td>Qualitative narrative only</td></tr>
    </table>
    """
    assert parse_html(html) == []
