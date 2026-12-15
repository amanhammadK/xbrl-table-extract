"""JSON, CSV, and plain-text exporters for financial tables and audit reports."""

from __future__ import annotations

import csv
import io
import json
from decimal import Decimal
from typing import Any, Literal

from fin_table_check.models import AuditReport, FinancialTable, GrowthMetric, RatioMetric
from fin_table_check.normalizer import format_decimal

CsvLayout = Literal["long", "wide"]


def _dec(value: Decimal | None) -> str | None:
    if value is None:
        return None
    return format_decimal(value)


def table_to_dict(table: FinancialTable) -> dict[str, Any]:
    """Serialize a FinancialTable to a JSON-compatible dictionary."""
    return {
        "table_id": table.table_id,
        "title": table.title,
        "statement_type": table.statement_type,
        "source_format": table.source_format,
        "currency": table.currency,
        "scale_label": table.scale_label,
        "scale_multiplier": format_decimal(table.scale_multiplier),
        "periods": list(table.periods),
        "rows": [
            {
                "index": row.index,
                "label": row.label,
                "canonical_key": row.canonical_key,
                "indent_level": row.indent_level,
                "is_section_header": row.is_section_header,
                "is_total": row.is_total,
                "xbrl_tags": list(row.xbrl_tags),
                "values": {
                    period: _dec(row.values[i] if i < len(row.values) else None)
                    for i, period in enumerate(table.periods)
                },
            }
            for row in table.rows
        ],
    }


def ratio_to_dict(ratio: RatioMetric) -> dict[str, Any]:
    """Serialize a RatioMetric to a JSON-compatible dictionary."""
    return {
        "name": ratio.name,
        "period": ratio.period,
        "value": _dec(ratio.value),
        "unit": ratio.unit,
        "formula": ratio.formula,
        "components": {k: format_decimal(v) for k, v in ratio.components.items()},
    }


def growth_to_dict(metric: GrowthMetric) -> dict[str, Any]:
    """Serialize a GrowthMetric to a JSON-compatible dictionary."""
    return {
        "table_id": metric.table_id,
        "label": metric.label,
        "canonical_key": metric.canonical_key,
        "from_period": metric.from_period,
        "to_period": metric.to_period,
        "from_value": format_decimal(metric.from_value),
        "to_value": format_decimal(metric.to_value),
        "delta": format_decimal(metric.delta),
        "pct_change": _dec(metric.pct_change),
        "period_type": metric.period_type,
    }


def report_to_dict(report: AuditReport) -> dict[str, Any]:
    """Serialize an AuditReport to a JSON-compatible dictionary."""
    return {
        "source": report.source,
        "passed": report.passed,
        "summary": {
            "tables_extracted": report.summary.tables_extracted,
            "checks_total": report.summary.checks_total,
            "checks_passed": report.summary.checks_passed,
            "checks_failed": report.summary.checks_failed,
            "ratios_computed": report.summary.ratios_computed,
            "growth_metrics_computed": report.summary.growth_metrics_computed,
            "anomalies_error": report.summary.anomalies_error,
            "anomalies_warning": report.summary.anomalies_warning,
        },
        "tables": [table_to_dict(t) for t in report.tables],
        "checks": [
            {
                "check_id": c.check_id,
                "category": c.category,
                "table_id": c.table_id,
                "description": c.description,
                "period": c.period,
                "expected": format_decimal(c.expected),
                "actual": format_decimal(c.actual),
                "difference": format_decimal(c.difference),
                "tolerance": format_decimal(c.tolerance),
                "passed": c.passed,
                "severity": c.severity,
            }
            for c in report.checks
        ],
        "ratios": [ratio_to_dict(r) for r in report.ratios],
        "growth": [growth_to_dict(g) for g in report.growth],
        "anomalies": [
            {
                "code": a.code,
                "severity": a.severity,
                "period": a.period,
                "metric": a.metric,
                "message": a.message,
                "value": _dec(a.value),
            }
            for a in report.anomalies
        ],
    }


def export_tables_json(tables: list[FinancialTable], *, indent: int = 2) -> str:
    """Export extracted tables as formatted JSON."""
    return json.dumps({"tables": [table_to_dict(t) for t in tables]}, indent=indent)


def export_report_json(report: AuditReport, *, indent: int = 2) -> str:
    """Export a complete AuditReport as formatted JSON."""
    return json.dumps(report_to_dict(report), indent=indent)


def export_ratios_json(ratios: list[RatioMetric], *, indent: int = 2) -> str:
    """Export computed ratios as formatted JSON."""
    return json.dumps({"ratios": [ratio_to_dict(r) for r in ratios]}, indent=indent)


def export_growth_json(growth: list[GrowthMetric], *, indent: int = 2) -> str:
    """Export computed growth rates as formatted JSON."""
    return json.dumps({"growth": [growth_to_dict(g) for g in growth]}, indent=indent)


def export_tables_csv(tables: list[FinancialTable], *, layout: CsvLayout = "long") -> str:
    """Export extracted tables to CSV in tidy long form or wide period-column form."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")

    if layout == "long":
        writer.writerow(
            [
                "table_id",
                "title",
                "statement_type",
                "currency",
                "scale",
                "row_index",
                "label",
                "canonical_key",
                "is_total",
                "period",
                "value",
            ]
        )
        for table in tables:
            for row in table.rows:
                if row.is_section_header:
                    continue
                for col_idx, period in enumerate(table.periods):
                    val = row.values[col_idx] if col_idx < len(row.values) else None
                    writer.writerow(
                        [
                            table.table_id,
                            table.title,
                            table.statement_type,
                            table.currency or "",
                            table.scale_label,
                            row.index,
                            row.label,
                            row.canonical_key or "",
                            str(row.is_total).lower(),
                            period,
                            "" if val is None else format_decimal(val),
                        ]
                    )
        return buf.getvalue()

    if layout == "wide":
        all_periods: list[str] = []
        for table in tables:
            for period in table.periods:
                if period not in all_periods:
                    all_periods.append(period)
        writer.writerow(
            [
                "table_id",
                "statement_type",
                "currency",
                "scale",
                "label",
                "canonical_key",
                "is_total",
                *all_periods,
            ]
        )
        for table in tables:
            period_to_idx = {p: i for i, p in enumerate(table.periods)}
            for row in table.rows:
                if row.is_section_header:
                    continue
                row_vals = []
                for p in all_periods:
                    idx = period_to_idx.get(p)
                    val = row.values[idx] if idx is not None and idx < len(row.values) else None
                    row_vals.append("" if val is None else format_decimal(val))
                writer.writerow(
                    [
                        table.table_id,
                        table.statement_type,
                        table.currency or "",
                        table.scale_label,
                        row.label,
                        row.canonical_key or "",
                        str(row.is_total).lower(),
                        *row_vals,
                    ]
                )
        return buf.getvalue()

    raise ValueError(f"Unsupported CSV layout: {layout!r}")


def export_ratios_csv(ratios: list[RatioMetric]) -> str:
    """Export computed ratios to CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["period", "name", "value", "unit", "formula"])
    for r in ratios:
        writer.writerow(
            [
                r.period,
                r.name,
                "" if r.value is None else format_decimal(r.value),
                r.unit,
                r.formula,
            ]
        )
    return buf.getvalue()


def export_growth_csv(growth: list[GrowthMetric]) -> str:
    """Export period-over-period growth metrics to CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        [
            "table_id",
            "label",
            "canonical_key",
            "from_period",
            "to_period",
            "period_type",
            "from_value",
            "to_value",
            "delta",
            "pct_change",
        ]
    )
    for g in growth:
        writer.writerow(
            [
                g.table_id,
                g.label,
                g.canonical_key or "",
                g.from_period,
                g.to_period,
                g.period_type,
                format_decimal(g.from_value),
                format_decimal(g.to_value),
                format_decimal(g.delta),
                "" if g.pct_change is None else format_decimal(g.pct_change),
            ]
        )
    return buf.getvalue()


def _format_ascii_table(
    headers: list[str], rows: list[list[str]], right_align_from: int = 1
) -> str:
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            if i < len(widths):
                widths[i] = max(widths[i], len(cell))

    def fmt_row(cells: list[str]) -> str:
        parts = []
        for i, cell in enumerate(cells):
            w = widths[i]
            parts.append(cell.rjust(w) if i >= right_align_from else cell.ljust(w))
        return " | ".join(parts)

    sep = "-+-".join("-" * w for w in widths)
    lines = [fmt_row(headers), sep]
    lines.extend(fmt_row(r) for r in rows)
    return "\n".join(lines)


def format_tables_text(tables: list[FinancialTable]) -> str:
    """Render extracted tables as clean ASCII tables."""
    sections: list[str] = []
    for table in tables:
        meta = [table.statement_type]
        if table.currency:
            meta.append(table.currency)
        meta.append(f"scale={table.scale_label}")
        header = f"[{table.table_id}] {table.title} ({', '.join(meta)})"
        rows_str: list[list[str]] = []
        for row in table.rows:
            prefix = "  " * row.indent_level
            label = f"{prefix}{row.label}"
            if row.is_section_header:
                rows_str.append([label, *([""] * len(table.periods))])
            else:
                vals = [
                    "-" if v is None else format_decimal(v)
                    for v in row.values[: len(table.periods)]
                ]
                rows_str.append([label, *vals])
        sections.append(f"{header}\n{_format_ascii_table(['Line Item', *table.periods], rows_str)}")
    return "\n\n".join(sections)


def format_ratios_text(ratios: list[RatioMetric]) -> str:
    """Render financial ratios as an ASCII table."""
    if not ratios:
        return "No financial ratios could be computed from the extracted tables."
    rows: list[list[str]] = []
    for r in ratios:
        if r.value is None:
            val_str = "N/A"
        elif r.unit == "percent":
            val_str = f"{format_decimal((r.value * 100).quantize(Decimal('0.01')))}%"
        elif r.unit == "ratio":
            val_str = f"{format_decimal(r.value)}x"
        else:
            val_str = format_decimal(r.value)
        rows.append([r.period, r.name, val_str, r.formula])
    return _format_ascii_table(["Period", "Ratio", "Value", "Formula"], rows, right_align_from=2)


def format_growth_text(growth: list[GrowthMetric]) -> str:
    """Render period-over-period growth metrics as an ASCII table."""
    if not growth:
        return "No multi-period growth rates could be computed."
    rows: list[list[str]] = []
    for g in growth:
        if g.pct_change is None:
            pct_str = "N/A"
        else:
            pct_val = (g.pct_change * 100).quantize(Decimal("0.01"))
            sign = "+" if pct_val > 0 else ""
            pct_str = f"{sign}{format_decimal(pct_val)}%"
        rows.append(
            [
                g.label,
                f"{g.from_period} -> {g.to_period} ({g.period_type})",
                format_decimal(g.from_value),
                format_decimal(g.to_value),
                pct_str,
            ]
        )
    return _format_ascii_table(
        ["Line Item", "Transition", "From", "To", "Change"],
        rows,
        right_align_from=2,
    )


def format_report_text(report: AuditReport) -> str:
    """Render a full human-readable terminal audit report."""
    status = "PASS" if report.passed else "FAIL"
    s = report.summary
    lines = [
        f"Audit Result: {status} ({report.source})",
        (
            f"Summary: {s.tables_extracted} table(s), "
            f"{s.checks_passed}/{s.checks_total} checks passed, "
            f"{s.ratios_computed} ratio(s), "
            f"{s.anomalies_error} error(s), {s.anomalies_warning} warning(s)"
        ),
    ]

    if report.checks:
        lines.append("")
        lines.append("Accounting Identity & Subtotal Checks:")
        chk_rows = [
            [
                "PASS" if c.passed else "FAIL",
                c.period,
                c.category,
                c.description,
                format_decimal(c.expected),
                format_decimal(c.actual),
                format_decimal(c.difference),
            ]
            for c in report.checks
        ]
        lines.append(
            _format_ascii_table(
                ["Status", "Period", "Category", "Check", "Expected", "Actual", "Diff"],
                chk_rows,
                right_align_from=4,
            )
        )

    if report.ratios:
        lines.append("")
        lines.append("Key Financial Ratios:")
        lines.append(format_ratios_text(report.ratios))

    if report.anomalies:
        lines.append("")
        lines.append("Anomalies:")
        anom_rows = [[a.severity.upper(), a.code, a.period, a.message] for a in report.anomalies]
        lines.append(
            _format_ascii_table(
                ["Severity", "Code", "Period", "Detail"],
                anom_rows,
                right_align_from=4,
            )
        )

    return "\n".join(lines)
