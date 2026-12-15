"""Typed data models for extracted financial tables and audit outputs."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

StatementType = Literal["balance_sheet", "income_statement", "cash_flow", "unknown"]
SourceFormat = Literal["html", "markdown"]
CheckCategory = Literal["balance_sheet", "income_statement", "cash_flow", "subtotal", "cross_table"]
Severity = Literal["error", "warning", "info"]
PeriodType = Literal["YoY", "QoQ", "period"]
RatioUnit = Literal["ratio", "percent", "currency"]


@dataclass(frozen=True)
class ParsedNumber:
    """Result of normalizing a single financial cell string."""

    raw: str
    value: Decimal | None
    currency: str | None = None
    scale: Decimal = Decimal("1")
    is_percent: bool = False
    is_negative_paren: bool = False
    is_dash: bool = False


@dataclass
class TableRow:
    """A single normalized row in an extracted financial statement table."""

    index: int
    label: str
    values: list[Decimal | None]
    raw_cells: list[str] = field(default_factory=list)
    indent_level: int = 0
    is_section_header: bool = False
    is_total: bool = False
    canonical_key: str | None = None
    xbrl_tags: list[str] = field(default_factory=list)
    currencies: list[str | None] = field(default_factory=list)


@dataclass
class FinancialTable:
    """A structured financial statement table parsed from HTML or Markdown."""

    table_id: str
    title: str
    statement_type: StatementType
    periods: list[str]
    currency: str | None
    scale_multiplier: Decimal
    scale_label: str
    rows: list[TableRow]
    source_format: SourceFormat

    def row_by_canonical(self, canonical_key: str) -> TableRow | None:
        """Return the first row matching a canonical accounting key."""
        for row in self.rows:
            if row.canonical_key == canonical_key:
                return row
        return None

    def rows_by_canonical(self, canonical_key: str) -> list[TableRow]:
        """Return all rows matching a canonical accounting key."""
        return [row for row in self.rows if row.canonical_key == canonical_key]


@dataclass(frozen=True)
class IdentityCheck:
    """Outcome of a single accounting-identity or subtotal check."""

    check_id: str
    category: CheckCategory
    table_id: str
    description: str
    period: str
    expected: Decimal
    actual: Decimal
    difference: Decimal
    tolerance: Decimal
    passed: bool
    severity: Severity = "error"


@dataclass(frozen=True)
class GrowthMetric:
    """Period-over-period growth rate for a financial line item."""

    table_id: str
    label: str
    canonical_key: str | None
    from_period: str
    to_period: str
    from_value: Decimal
    to_value: Decimal
    delta: Decimal
    pct_change: Decimal | None
    period_type: PeriodType


@dataclass(frozen=True)
class RatioMetric:
    """A computed financial ratio for a specific reporting period."""

    name: str
    period: str
    value: Decimal | None
    unit: RatioUnit
    formula: str
    components: dict[str, Decimal] = field(default_factory=dict)


@dataclass(frozen=True)
class Anomaly:
    """A flagged financial, structural, or ratio anomaly."""

    code: str
    severity: Severity
    period: str
    metric: str
    message: str
    value: Decimal | None = None


@dataclass
class AuditSummary:
    """Aggregate pass/fail counts across an audit report."""

    tables_extracted: int
    checks_total: int
    checks_passed: int
    checks_failed: int
    ratios_computed: int
    growth_metrics_computed: int
    anomalies_error: int
    anomalies_warning: int


@dataclass
class AuditReport:
    """Complete audit report for a parsed financial filing or document."""

    source: str
    tables: list[FinancialTable]
    checks: list[IdentityCheck]
    ratios: list[RatioMetric]
    growth: list[GrowthMetric]
    anomalies: list[Anomaly]
    passed: bool
    summary: AuditSummary
