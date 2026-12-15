# xbrl-table-extract

Pure-Python HTML/iXBRL and Markdown financial statement table extractor and accounting-identity auditor.

`xbrl-table-extract` (package `fin_table_check`, CLI `fin-table-check`) parses structured tables from SEC filings, inline XBRL documents, and Markdown reports using only the Python 3.10+ standard library. All numeric parsing and accounting verification runs on `decimal.Decimal` without binary floating-point rounding drift.

## What It Does

- Parses HTML tables (including multi-row `<thead>` headers, `colspan`/`rowspan` expansion, split EDGAR currency/parenthesis columns, and `<ix:nonFraction>` tags) and Markdown pipe tables.
- Normalizes parenthetical negatives (`(1,234)` -> `-1234`), scale suffixes (`K`, `M`, `B`, `T`), table-level unit captions (`(in millions)`, `(in thousands)`), percentages, dashes, and currency codes (`USD`, `EUR`, `GBP`, `JPY`, `CAD`, `AUD`, `CHF`, `CNY`, `INR`).
- Classifies statements (`balance_sheet`, `income_statement`, `cash_flow`) and maps line items and XBRL tags (`us-gaap:*`) to canonical accounting keys.
- Verifies accounting identities:
  - Balance sheet: `Total Assets == Total Liabilities + Total Equity`, `Current + Non-Current == Total`, and `Total Liabilities & Equity == Total Assets`.
  - Income statement: `Gross Profit == Revenue - Cost of Revenue`, `Operating Income == Gross Profit - Operating Expenses`, `Net Income == Income Before Tax - Income Tax Expense`.
  - Cash flow statement: `Net Change in Cash == Operating + Investing + Financing (+ FX Effect)`, `Ending Cash == Beginning Cash + Net Change in Cash`.
  - Generic additive subtotals and cross-table cash tie-outs between Balance Sheet and Cash Flow Statement.
- Computes chronological YoY/QoQ growth rates (handling reverse-chronological filing columns such as `2024 | 2023`), key financial ratios (current ratio, quick ratio, debt-to-equity, gross/operating/net margins, ROA, ROE, free cash flow, OCF/net income), and flags ratio or accounting anomalies.
- Exports clean JSON, CSV (long or wide layout), and ASCII tables.

## Architecture

```text
HTML / iXBRL / Markdown
          |
          v
+-------------------+     colspan/rowspan grid, EDGAR column merge,
|     parser.py     | --> ix:nonFraction metadata, Markdown pipe tables
+-------------------+
          |
          v
+-------------------+     Decimal normalization, parenthetical negatives,
|   normalizer.py   | --> currencies, K/M/B suffixes, scale captions
+-------------------+
          |
          v
+-------------------+     us-gaap concept + label regex mapping,
|   classifier.py   | --> balance_sheet / income_statement / cash_flow
+-------------------+
          |
          v
+-------------------+     accounting identities, subtotal sums,
|    auditor.py     | --> YoY/QoQ growth, ratios, anomaly detection
+-------------------+
          |
          v
+-------------------+
|    exporter.py    | --> JSON / CSV (long & wide) / ASCII text CLI
+-------------------+
```

## Installation

Requires Python 3.10 or newer. No third-party runtime dependencies.

```bash
pip install git+https://github.com/amanhammadK/xbrl-table-extract.git
```

For local development with linting and tests:

```bash
git clone https://github.com/amanhammadK/xbrl-table-extract.git
cd xbrl-table-extract
pip install -e ".[dev]"
```

## CLI Usage

### Audit a filing for accounting-identity and ratio anomalies

```bash
fin-table-check audit filing_10k.html --tolerance 1
```

Sample output:

```text
Audit Result: PASS (filing_10k.html)
Summary: 3 table(s), 18/18 checks passed, 18 ratio(s), 0 error(s), 0 warning(s)

Accounting Identity & Subtotal Checks:
Status | Period | Category         | Check                                            | Expected | Actual | Diff
-------+--------+------------------+--------------------------------------------------+----------+--------+-----
PASS   | 2024   | balance_sheet    | Total Assets == Total Liabilities + Total Equity |     3000 |   3000 |    0
PASS   | 2024   | income_statement | Gross Profit == Revenue - Cost of Revenue        |     1200 |   1200 |    0
PASS   | 2024   | cash_flow        | Ending Cash == Beginning Cash + Net Change       |      700 |    700 |    0

Key Financial Ratios:
Period | Ratio            |   Value | Formula
-------+------------------+---------+----------------------------------------------------
FY2024 | current_ratio    |      2x | total_current_assets / total_current_liabilities
FY2024 | debt_to_equity   | 0.7333x | total_debt / total_equity
FY2024 | gross_margin     |     60% | gross_profit / revenue
FY2024 | operating_margin |     25% | operating_income / revenue
```

### Extract normalized tables to CSV or JSON

```bash
fin-table-check extract filing_10k.html --format csv --csv-layout wide -o statements.csv
fin-table-check extract report.md --format json --apply-scale
cat report.md | fin-table-check extract - --format text
```

### Compute ratios or YoY/QoQ growth directly

```bash
fin-table-check ratios filing_10k.html --format csv
fin-table-check growth filing_10k.html --format text
```

## Subcommands and Flags

| Subcommand | Description | Key Flags |
| --- | --- | --- |
| `extract <source>` | Parse and normalize tables to JSON, CSV, or ASCII text | `--format {json,csv,text}`, `--csv-layout {long,wide}`, `--input-format {auto,html,markdown}`, `--apply-scale`, `-o/--output` |
| `audit <source>` | Verify accounting identities, subtotals, ratios, and anomalies | `--format {text,json}`, `--tolerance <decimal>`, `--strict`, `--input-format`, `--apply-scale`, `-o/--output` |
| `ratios <source>` | Compute liquidity, leverage, profitability, and cash-flow ratios | `--format {text,json,csv}`, `--input-format`, `--apply-scale`, `-o/--output` |
| `growth <source>` | Compute chronological YoY/QoQ period-over-period growth rates | `--format {text,json,csv}`, `--input-format`, `--apply-scale`, `-o/--output` |

Pass `-` as `<source>` to read HTML or Markdown from `stdin`.

### Exit Codes

- `0`: Extraction succeeded or all required audit checks passed.
- `1`: One or more accounting-identity checks or error anomalies failed (or warnings present with `--strict`).
- `2`: Invalid CLI usage, unreadable file, or no financial tables detected.

## Python API

```python
from decimal import Decimal
from fin_table_check import AuditConfig, audit_tables, export_report_json, parse_file

tables = parse_file("filing_10k.html")
report = audit_tables(tables, source="filing_10k.html", config=AuditConfig(tolerance=Decimal("1")))

print(report.passed, report.summary.checks_passed, "/", report.summary.checks_total)
print(export_report_json(report))
```

## Development and Testing

```bash
ruff format --check src tests
ruff check src tests
pytest -q
python -m fin_table_check --help
```

## License

MIT License. See [LICENSE](LICENSE).
