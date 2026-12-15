"""Command-line interface for fin-table-check (xbrl-table-extract)."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from decimal import Decimal, InvalidOperation
from pathlib import Path

from fin_table_check import __version__
from fin_table_check.auditor import AuditConfig, audit_tables
from fin_table_check.exporter import (
    CsvLayout,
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
from fin_table_check.models import FinancialTable
from fin_table_check.parser import InputFormat, parse_document, parse_file


def _parse_decimal_arg(raw: str) -> Decimal:
    try:
        val = Decimal(raw)
    except InvalidOperation as exc:
        raise argparse.ArgumentTypeError(f"Invalid decimal value: {raw!r}") from exc
    if val < 0:
        raise argparse.ArgumentTypeError(f"Value must be non-negative: {raw!r}")
    return val


def _load_tables(
    source: str,
    input_format: InputFormat,
    apply_scale: bool,
) -> tuple[str, list[FinancialTable]]:
    if source == "-":
        text = sys.stdin.read()
        return "<stdin>", parse_document(text, fmt=input_format, apply_scale=apply_scale)
    path = Path(source)
    if not path.is_file():
        raise FileNotFoundError(f"Input file not found: {source}")
    return str(path), parse_file(path, fmt=input_format, apply_scale=apply_scale)


def _emit_output(content: str, output_path: str | None) -> None:
    if output_path:
        Path(output_path).write_text(
            content + ("\n" if not content.endswith("\n") else ""), encoding="utf-8"
        )
    else:
        print(content)


def _add_common_input_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "source",
        help="Path to HTML, iXBRL, or Markdown filing, or '-' to read from stdin.",
    )
    parser.add_argument(
        "--input-format",
        choices=("auto", "html", "markdown"),
        default="auto",
        help="Input document format (default: auto).",
    )
    parser.add_argument(
        "--apply-scale",
        action="store_true",
        help="Multiply reported figures by detected table scale (e.g. millions -> base units).",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Write output to a file path instead of stdout.",
    )


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="fin-table-check",
        description=(
            "Extract HTML/iXBRL and Markdown financial statement tables, verify accounting "
            "identities and subtotals, compute ratios and growth rates, and flag anomalies."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # extract
    p_extract = subparsers.add_parser(
        "extract",
        help="Extract and normalize financial tables to JSON, CSV, or ASCII text.",
    )
    _add_common_input_args(p_extract)
    p_extract.add_argument(
        "--format",
        choices=("json", "csv", "text"),
        default="json",
        help="Output format (default: json).",
    )
    p_extract.add_argument(
        "--csv-layout",
        choices=("long", "wide"),
        default="long",
        help="CSV table layout when --format csv is selected (default: long).",
    )

    # audit
    p_audit = subparsers.add_parser(
        "audit",
        help="Verify balance sheet, income statement, cash flow, and subtotal identities.",
    )
    _add_common_input_args(p_audit)
    p_audit.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text).",
    )
    p_audit.add_argument(
        "--tolerance",
        type=_parse_decimal_arg,
        default=Decimal("1"),
        help="Absolute rounding tolerance for identity checks in reported units (default: 1).",
    )
    p_audit.add_argument(
        "--strict",
        action="store_true",
        help="Return exit code 1 when warning-level anomalies or warnings are detected.",
    )

    # ratios
    p_ratios = subparsers.add_parser(
        "ratios",
        help="Compute liquidity, leverage, profitability, and cash-flow ratios.",
    )
    _add_common_input_args(p_ratios)
    p_ratios.add_argument(
        "--format",
        choices=("text", "json", "csv"),
        default="text",
        help="Output format (default: text).",
    )

    # growth
    p_growth = subparsers.add_parser(
        "growth",
        help="Compute chronological YoY/QoQ period-over-period growth rates.",
    )
    _add_common_input_args(p_growth)
    p_growth.add_argument(
        "--format",
        choices=("text", "json", "csv"),
        default="text",
        help="Output format (default: text).",
    )

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint returning process exit status."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        source_label, tables = _load_tables(
            args.source,
            input_format=args.input_format,
            apply_scale=args.apply_scale,
        )
    except (FileNotFoundError, OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if not tables:
        print(f"Error: No financial tables found in {source_label}", file=sys.stderr)
        return 2

    if args.command == "extract":
        if args.format == "json":
            output = export_tables_json(tables)
        elif args.format == "csv":
            layout: CsvLayout = args.csv_layout
            output = export_tables_csv(tables, layout=layout)
        else:
            output = format_tables_text(tables)
        _emit_output(output, args.output)
        return 0

    if args.command == "audit":
        cfg = AuditConfig(tolerance=args.tolerance)
        report = audit_tables(tables, source=source_label, config=cfg)
        output = export_report_json(report) if args.format == "json" else format_report_text(report)
        _emit_output(output, args.output)
        if not report.passed:
            return 1
        if args.strict and report.summary.anomalies_warning > 0:
            return 1
        return 0

    if args.command == "ratios":
        report = audit_tables(tables, source=source_label)
        if args.format == "json":
            output = export_ratios_json(report.ratios)
        elif args.format == "csv":
            output = export_ratios_csv(report.ratios)
        else:
            output = format_ratios_text(report.ratios)
        _emit_output(output, args.output)
        return 0

    if args.command == "growth":
        report = audit_tables(tables, source=source_label)
        if args.format == "json":
            output = export_growth_json(report.growth)
        elif args.format == "csv":
            output = export_growth_csv(report.growth)
        else:
            output = format_growth_text(report.growth)
        _emit_output(output, args.output)
        return 0

    parser.error(f"Unknown command: {args.command}")
    return 2
