"""xbrl-table-extract: HTML/iXBRL and Markdown financial table extractor and auditor."""

from __future__ import annotations

from fin_table_check.auditor import AuditConfig, audit_tables
from fin_table_check.exporter import (
    export_growth_csv,
    export_growth_json,
    export_ratios_csv,
    export_ratios_json,
    export_report_json,
    export_tables_csv,
    export_tables_json,
    format_growth_text,
    format_ratios_text,
    format_report_text,
    format_tables_text,
)
from fin_table_check.models import (
    Anomaly,
    AuditReport,
    AuditSummary,
    FinancialTable,
    GrowthMetric,
    IdentityCheck,
    ParsedNumber,
    RatioMetric,
    TableRow,
)
from fin_table_check.normalizer import (
    detect_currency_in_text,
    detect_scale_in_text,
    format_decimal,
    parse_financial_number,
)
from fin_table_check.parser import (
    detect_input_format,
    parse_document,
    parse_file,
    parse_html,
    parse_markdown,
)

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "Anomaly",
    "AuditConfig",
    "AuditReport",
    "AuditSummary",
    "FinancialTable",
    "GrowthMetric",
    "IdentityCheck",
    "ParsedNumber",
    "RatioMetric",
    "TableRow",
    "audit_tables",
    "detect_currency_in_text",
    "detect_input_format",
    "detect_scale_in_text",
    "export_growth_csv",
    "export_growth_json",
    "export_ratios_csv",
    "export_ratios_json",
    "export_report_json",
    "export_tables_csv",
    "export_tables_json",
    "format_decimal",
    "format_growth_text",
    "format_ratios_text",
    "format_report_text",
    "format_tables_text",
    "parse_document",
    "parse_file",
    "parse_financial_number",
    "parse_html",
    "parse_markdown",
]
