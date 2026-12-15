"""Accounting-identity checks, subtotals, growth rates, ratios, and anomaly detection."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from fin_table_check.models import (
    Anomaly,
    AuditReport,
    AuditSummary,
    FinancialTable,
    GrowthMetric,
    IdentityCheck,
    PeriodType,
    RatioMetric,
    TableRow,
)
from fin_table_check.normalizer import format_decimal

_QUANT_4 = Decimal("0.0001")

_MONTH_TO_NUM = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}

_GROWTH_ANOMALY_KEYS = {
    "revenue",
    "gross_profit",
    "operating_income",
    "net_income",
    "total_assets",
    "total_liabilities",
    "total_equity",
    "operating_cash_flow",
}

_NON_ADDITIVE_TOTAL_KEYS = {
    "gross_profit",
    "operating_income",
    "income_before_tax",
    "net_income",
    "net_change_in_cash",
    "ending_cash",
    "total_liabilities_and_equity",
    "total_assets",
    "total_liabilities",
}


@dataclass(frozen=True)
class AuditConfig:
    """Thresholds and tolerances controlling accounting verification and anomaly detection."""

    tolerance: Decimal = Decimal("1")
    relative_tolerance: Decimal = Decimal("0.0005")
    min_current_ratio: Decimal = Decimal("1.0")
    max_debt_to_equity: Decimal = Decimal("5.0")
    growth_anomaly_threshold: Decimal = Decimal("0.50")


@dataclass(frozen=True)
class _ParsedPeriod:
    col_index: int
    label: str
    year: int | None
    quarter: int | None
    month: int | None
    is_quarterly: bool
    canonical_period: str


def _parse_period_label(label: str, col_index: int) -> _ParsedPeriod:
    cleaned = label.strip()
    lower = cleaned.lower()

    # Match Q1 2024 / 2024 Q1 / Q1 FY2024
    q_match = re.search(r"\bq([1-4])\s*(?:fy\s*)?((?:19|20)\d{2})\b", lower)
    if not q_match:
        q_match = re.search(r"\b((?:19|20)\d{2})\s*q([1-4])\b", lower)
        if q_match:
            year = int(q_match.group(1))
            quarter = int(q_match.group(2))
            return _ParsedPeriod(
                col_index=col_index,
                label=cleaned,
                year=year,
                quarter=quarter,
                month=quarter * 3,
                is_quarterly=True,
                canonical_period=f"{year}-Q{quarter}",
            )
    else:
        quarter = int(q_match.group(1))
        year = int(q_match.group(2))
        return _ParsedPeriod(
            col_index=col_index,
            label=cleaned,
            year=year,
            quarter=quarter,
            month=quarter * 3,
            is_quarterly=True,
            canonical_period=f"{year}-Q{quarter}",
        )

    is_three_months = "three months" in lower or "quarter" in lower

    # Match ISO date YYYY-MM-DD
    iso_match = re.search(r"\b((?:19|20)\d{2})-(\d{1,2})-(\d{1,2})\b", lower)
    if iso_match:
        year = int(iso_match.group(1))
        month = int(iso_match.group(2))
        quarter = ((month - 1) // 3) + 1
        canon = f"{year}-Q{quarter}" if is_three_months else f"FY{year}"
        return _ParsedPeriod(
            col_index=col_index,
            label=cleaned,
            year=year,
            quarter=quarter if is_three_months else None,
            month=month,
            is_quarterly=is_three_months,
            canonical_period=canon,
        )

    # Match Month Day, Year (e.g. December 31, 2024 or March 31, 2024)
    mdy_match = re.search(
        r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
        r"aug(?:ust)?|sep(?:t|tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?\s+"
        r"\d{1,2},?\s+((?:19|20)\d{2})\b",
        lower,
    )
    if mdy_match:
        month = _MONTH_TO_NUM[mdy_match.group(1)]
        year = int(mdy_match.group(2))
        quarter = ((month - 1) // 3) + 1
        canon = f"{year}-Q{quarter}" if is_three_months else f"FY{year}"
        return _ParsedPeriod(
            col_index=col_index,
            label=cleaned,
            year=year,
            quarter=quarter if is_three_months else None,
            month=month,
            is_quarterly=is_three_months,
            canonical_period=canon,
        )

    # Match FY2024 or 2024
    y_match = re.search(r"\b(?:fy\s*)?((?:19|20)\d{2})\b", lower)
    if y_match:
        year = int(y_match.group(1))
        return _ParsedPeriod(
            col_index=col_index,
            label=cleaned,
            year=year,
            quarter=None,
            month=12,
            is_quarterly=False,
            canonical_period=f"FY{year}",
        )

    return _ParsedPeriod(
        col_index=col_index,
        label=cleaned,
        year=None,
        quarter=None,
        month=None,
        is_quarterly=False,
        canonical_period=cleaned,
    )


def _order_periods(periods: list[str]) -> list[_ParsedPeriod]:
    parsed = [_parse_period_label(label, idx) for idx, label in enumerate(periods)]
    if all(p.year is not None for p in parsed):
        return sorted(
            parsed,
            key=lambda p: (
                p.year or 0,
                p.quarter or 0,
                p.month or 12,
                p.col_index,
            ),
        )
    return parsed


def _within_tolerance(
    expected: Decimal,
    actual: Decimal,
    config: AuditConfig,
) -> tuple[bool, Decimal, Decimal]:
    diff = actual - expected
    effective_tol = max(
        config.tolerance,
        (max(abs(expected), abs(actual)) * config.relative_tolerance).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        ),
    )
    return abs(diff) <= effective_tol, diff, effective_tol


def _val_at(row: TableRow | None, col_idx: int) -> Decimal | None:
    if row is None or col_idx >= len(row.values):
        return None
    return row.values[col_idx]


def _check_balance_sheet(table: FinancialTable, config: AuditConfig) -> list[IdentityCheck]:
    checks: list[IdentityCheck] = []
    r_assets = table.row_by_canonical("total_assets")
    r_curr_assets = table.row_by_canonical("total_current_assets")
    r_noncurr_assets = table.row_by_canonical("total_non_current_assets")
    r_liab = table.row_by_canonical("total_liabilities")
    r_curr_liab = table.row_by_canonical("total_current_liabilities")
    r_noncurr_liab = table.row_by_canonical("total_non_current_liabilities")
    r_equity = table.row_by_canonical("total_equity")
    r_liab_eq = table.row_by_canonical("total_liabilities_and_equity")

    for col_idx, period in enumerate(table.periods):
        v_assets = _val_at(r_assets, col_idx)
        v_curr_assets = _val_at(r_curr_assets, col_idx)
        v_noncurr_assets = _val_at(r_noncurr_assets, col_idx)
        v_liab = _val_at(r_liab, col_idx)
        v_curr_liab = _val_at(r_curr_liab, col_idx)
        v_noncurr_liab = _val_at(r_noncurr_liab, col_idx)
        v_equity = _val_at(r_equity, col_idx)
        v_liab_eq = _val_at(r_liab_eq, col_idx)

        if v_assets is not None and v_liab is not None and v_equity is not None:
            expected = v_liab + v_equity
            passed, diff, tol = _within_tolerance(expected, v_assets, config)
            checks.append(
                IdentityCheck(
                    check_id=f"{table.table_id}:bs_accounting_equation:{period}",
                    category="balance_sheet",
                    table_id=table.table_id,
                    description="Total Assets == Total Liabilities + Total Equity",
                    period=period,
                    expected=expected,
                    actual=v_assets,
                    difference=diff,
                    tolerance=tol,
                    passed=passed,
                    severity="error",
                )
            )

        if v_assets is not None and v_liab_eq is not None:
            passed, diff, tol = _within_tolerance(v_assets, v_liab_eq, config)
            checks.append(
                IdentityCheck(
                    check_id=f"{table.table_id}:bs_assets_vs_liab_equity:{period}",
                    category="balance_sheet",
                    table_id=table.table_id,
                    description="Total Liabilities & Equity == Total Assets",
                    period=period,
                    expected=v_assets,
                    actual=v_liab_eq,
                    difference=diff,
                    tolerance=tol,
                    passed=passed,
                    severity="error",
                )
            )

        if v_liab is not None and v_equity is not None and v_liab_eq is not None:
            expected = v_liab + v_equity
            passed, diff, tol = _within_tolerance(expected, v_liab_eq, config)
            checks.append(
                IdentityCheck(
                    check_id=f"{table.table_id}:bs_liab_plus_equity_total:{period}",
                    category="balance_sheet",
                    table_id=table.table_id,
                    description="Total Liabilities + Total Equity == Total Liabilities & Equity",
                    period=period,
                    expected=expected,
                    actual=v_liab_eq,
                    difference=diff,
                    tolerance=tol,
                    passed=passed,
                    severity="error",
                )
            )

        if v_curr_assets is not None and v_noncurr_assets is not None and v_assets is not None:
            expected = v_curr_assets + v_noncurr_assets
            passed, diff, tol = _within_tolerance(expected, v_assets, config)
            checks.append(
                IdentityCheck(
                    check_id=f"{table.table_id}:bs_asset_components:{period}",
                    category="balance_sheet",
                    table_id=table.table_id,
                    description="Current Assets + Non-Current Assets == Total Assets",
                    period=period,
                    expected=expected,
                    actual=v_assets,
                    difference=diff,
                    tolerance=tol,
                    passed=passed,
                    severity="error",
                )
            )

        if v_curr_liab is not None and v_noncurr_liab is not None and v_liab is not None:
            expected = v_curr_liab + v_noncurr_liab
            passed, diff, tol = _within_tolerance(expected, v_liab, config)
            checks.append(
                IdentityCheck(
                    check_id=f"{table.table_id}:bs_liability_components:{period}",
                    category="balance_sheet",
                    table_id=table.table_id,
                    description=(
                        "Current Liabilities + Non-Current Liabilities == Total Liabilities"
                    ),
                    period=period,
                    expected=expected,
                    actual=v_liab,
                    difference=diff,
                    tolerance=tol,
                    passed=passed,
                    severity="error",
                )
            )

    return checks


def _uses_negative_expenses(table: FinancialTable) -> bool:
    for key in ("cost_of_revenue", "total_operating_expenses"):
        row = table.row_by_canonical(key)
        if row is not None:
            non_null = [v for v in row.values if v is not None and v != 0]
            if non_null and all(v < 0 for v in non_null):
                return True
    return False


def _check_income_statement(table: FinancialTable, config: AuditConfig) -> list[IdentityCheck]:
    checks: list[IdentityCheck] = []
    r_rev = table.row_by_canonical("revenue")
    r_cogs = table.row_by_canonical("cost_of_revenue")
    r_gp = table.row_by_canonical("gross_profit")
    r_opex = table.row_by_canonical("total_operating_expenses")
    r_opinc = table.row_by_canonical("operating_income")
    r_ebt = table.row_by_canonical("income_before_tax")
    r_tax = table.row_by_canonical("income_tax_expense")
    r_ni = table.row_by_canonical("net_income")
    neg_expenses = _uses_negative_expenses(table)

    for col_idx, period in enumerate(table.periods):
        v_rev = _val_at(r_rev, col_idx)
        v_cogs = _val_at(r_cogs, col_idx)
        v_gp = _val_at(r_gp, col_idx)
        v_opex = _val_at(r_opex, col_idx)
        v_opinc = _val_at(r_opinc, col_idx)
        v_ebt = _val_at(r_ebt, col_idx)
        v_tax = _val_at(r_tax, col_idx)
        v_ni = _val_at(r_ni, col_idx)

        if v_rev is not None and v_cogs is not None and v_gp is not None:
            expected = v_rev + v_cogs if v_cogs < 0 else v_rev - v_cogs
            passed, diff, tol = _within_tolerance(expected, v_gp, config)
            checks.append(
                IdentityCheck(
                    check_id=f"{table.table_id}:is_gross_profit:{period}",
                    category="income_statement",
                    table_id=table.table_id,
                    description="Gross Profit == Revenue - Cost of Revenue",
                    period=period,
                    expected=expected,
                    actual=v_gp,
                    difference=diff,
                    tolerance=tol,
                    passed=passed,
                    severity="error",
                )
            )

        if v_gp is not None and v_opex is not None and v_opinc is not None:
            expected = v_gp + v_opex if v_opex < 0 else v_gp - v_opex
            passed, diff, tol = _within_tolerance(expected, v_opinc, config)
            checks.append(
                IdentityCheck(
                    check_id=f"{table.table_id}:is_operating_income:{period}",
                    category="income_statement",
                    table_id=table.table_id,
                    description="Operating Income == Gross Profit - Operating Expenses",
                    period=period,
                    expected=expected,
                    actual=v_opinc,
                    difference=diff,
                    tolerance=tol,
                    passed=passed,
                    severity="error",
                )
            )

        if v_ebt is not None and v_tax is not None and v_ni is not None:
            expected = v_ebt + v_tax if neg_expenses else v_ebt - v_tax
            passed, diff, tol = _within_tolerance(expected, v_ni, config)
            checks.append(
                IdentityCheck(
                    check_id=f"{table.table_id}:is_net_income:{period}",
                    category="income_statement",
                    table_id=table.table_id,
                    description="Net Income == Income Before Tax - Income Tax Expense",
                    period=period,
                    expected=expected,
                    actual=v_ni,
                    difference=diff,
                    tolerance=tol,
                    passed=passed,
                    severity="error",
                )
            )

    return checks


def _check_cash_flow(table: FinancialTable, config: AuditConfig) -> list[IdentityCheck]:
    checks: list[IdentityCheck] = []
    r_ocf = table.row_by_canonical("operating_cash_flow")
    r_icf = table.row_by_canonical("investing_cash_flow")
    r_fcf = table.row_by_canonical("financing_cash_flow")
    r_fx = table.row_by_canonical("fx_effect_on_cash")
    r_change = table.row_by_canonical("net_change_in_cash")
    r_beg = table.row_by_canonical("beginning_cash")
    r_end = table.row_by_canonical("ending_cash")

    for col_idx, period in enumerate(table.periods):
        v_ocf = _val_at(r_ocf, col_idx)
        v_icf = _val_at(r_icf, col_idx)
        v_fcf = _val_at(r_fcf, col_idx)
        v_fx = _val_at(r_fx, col_idx)
        v_change = _val_at(r_change, col_idx)
        v_beg = _val_at(r_beg, col_idx)
        v_end = _val_at(r_end, col_idx)

        if v_ocf is not None and v_icf is not None and v_fcf is not None and v_change is not None:
            expected = v_ocf + v_icf + v_fcf + (v_fx if v_fx is not None else Decimal("0"))
            passed, diff, tol = _within_tolerance(expected, v_change, config)
            desc = (
                "Net Change in Cash == Operating + Investing + Financing + FX Effect"
                if v_fx is not None
                else "Net Change in Cash == Operating + Investing + Financing"
            )
            checks.append(
                IdentityCheck(
                    check_id=f"{table.table_id}:cf_net_change:{period}",
                    category="cash_flow",
                    table_id=table.table_id,
                    description=desc,
                    period=period,
                    expected=expected,
                    actual=v_change,
                    difference=diff,
                    tolerance=tol,
                    passed=passed,
                    severity="error",
                )
            )

        if v_beg is not None and v_change is not None and v_end is not None:
            expected = v_beg + v_change
            passed, diff, tol = _within_tolerance(expected, v_end, config)
            checks.append(
                IdentityCheck(
                    check_id=f"{table.table_id}:cf_ending_cash:{period}",
                    category="cash_flow",
                    table_id=table.table_id,
                    description="Ending Cash == Beginning Cash + Net Change in Cash",
                    period=period,
                    expected=expected,
                    actual=v_end,
                    difference=diff,
                    tolerance=tol,
                    passed=passed,
                    severity="error",
                )
            )

    return checks


def _check_subtotals(table: FinancialTable, config: AuditConfig) -> list[IdentityCheck]:
    """Verify additive subtotal rows against their immediately preceding section items."""
    checks: list[IdentityCheck] = []
    section_items: list[TableRow] = []

    for row in table.rows:
        if row.is_section_header:
            section_items = []
            continue

        if row.is_total:
            if row.canonical_key not in _NON_ADDITIVE_TOTAL_KEYS and len(section_items) >= 2:
                for col_idx, period in enumerate(table.periods):
                    actual = _val_at(row, col_idx)
                    if actual is None:
                        continue
                    constituent_vals = [
                        v for item in section_items if (v := _val_at(item, col_idx)) is not None
                    ]
                    if len(constituent_vals) < 2:
                        continue
                    expected = sum(constituent_vals, Decimal("0"))
                    passed, diff, tol = _within_tolerance(expected, actual, config)
                    checks.append(
                        IdentityCheck(
                            check_id=f"{table.table_id}:subtotal_r{row.index}:{period}",
                            category="subtotal",
                            table_id=table.table_id,
                            description=(
                                f"Subtotal '{row.label}' == sum of "
                                f"{len(constituent_vals)} constituent lines"
                            ),
                            period=period,
                            expected=expected,
                            actual=actual,
                            difference=diff,
                            tolerance=tol,
                            passed=passed,
                            severity="error",
                        )
                    )
            section_items = []
        else:
            section_items.append(row)

    return checks


def _collect_canonical_by_period(
    tables: list[FinancialTable],
) -> tuple[list[str], dict[str, dict[str, Decimal]]]:
    """Aggregate canonical values across tables keyed by normalized period."""
    period_order: list[str] = []
    metrics_by_period: dict[str, dict[str, Decimal]] = {}

    for table in tables:
        ordered = _order_periods(table.periods)
        for p in ordered:
            canon_period = p.canonical_period
            if canon_period not in period_order:
                period_order.append(canon_period)
            bucket = metrics_by_period.setdefault(canon_period, {})
            for row in table.rows:
                if row.canonical_key is None:
                    continue
                val = _val_at(row, p.col_index)
                if val is not None and row.canonical_key not in bucket:
                    bucket[row.canonical_key] = val

    return period_order, metrics_by_period


def _check_cross_table(tables: list[FinancialTable], config: AuditConfig) -> list[IdentityCheck]:
    """Check cross-statement cash tie-out between Balance Sheet and Cash Flow Statement."""
    bs_tables = [t for t in tables if t.statement_type == "balance_sheet"]
    cf_tables = [t for t in tables if t.statement_type == "cash_flow"]
    if not bs_tables or not cf_tables:
        return []

    checks: list[IdentityCheck] = []
    bs_cash_by_period: dict[str, Decimal] = {}
    for bs in bs_tables:
        r_cash = bs.row_by_canonical("cash_and_equivalents")
        if r_cash is None:
            continue
        for p in _order_periods(bs.periods):
            val = _val_at(r_cash, p.col_index)
            if val is not None:
                bs_cash_by_period[p.canonical_period] = val

    for cf in cf_tables:
        r_end = cf.row_by_canonical("ending_cash")
        if r_end is None:
            continue
        for p in _order_periods(cf.periods):
            cf_val = _val_at(r_end, p.col_index)
            bs_val = bs_cash_by_period.get(p.canonical_period)
            if cf_val is not None and bs_val is not None:
                passed, diff, tol = _within_tolerance(bs_val, cf_val, config)
                checks.append(
                    IdentityCheck(
                        check_id=f"cross_table:cash_tie_out:{p.canonical_period}",
                        category="cross_table",
                        table_id=cf.table_id,
                        description="Cash Flow Ending Cash == Balance Sheet Cash & Equivalents",
                        period=p.canonical_period,
                        expected=bs_val,
                        actual=cf_val,
                        difference=diff,
                        tolerance=tol,
                        passed=passed,
                        severity="warning",
                    )
                )
    return checks


def _compute_growth(tables: list[FinancialTable]) -> list[GrowthMetric]:
    metrics: list[GrowthMetric] = []
    for table in tables:
        ordered = _order_periods(table.periods)
        if len(ordered) < 2:
            continue
        for prev_p, curr_p in zip(ordered, ordered[1:], strict=False):
            period_type: PeriodType = "period"
            if prev_p.year is not None and curr_p.year is not None:
                if (
                    not prev_p.is_quarterly
                    and not curr_p.is_quarterly
                    and curr_p.year - prev_p.year == 1
                ):
                    period_type = "YoY"
                elif prev_p.is_quarterly and curr_p.is_quarterly:
                    prev_q_total = prev_p.year * 4 + (prev_p.quarter or 0)
                    curr_q_total = curr_p.year * 4 + (curr_p.quarter or 0)
                    if curr_q_total - prev_q_total == 1:
                        period_type = "QoQ"
                    elif curr_q_total - prev_q_total == 4:
                        period_type = "YoY"

            for row in table.rows:
                if row.is_section_header:
                    continue
                v_prev = _val_at(row, prev_p.col_index)
                v_curr = _val_at(row, curr_p.col_index)
                if v_prev is None or v_curr is None:
                    continue
                delta = v_curr - v_prev
                pct: Decimal | None = None
                if v_prev != 0:
                    pct = (delta / abs(v_prev)).quantize(_QUANT_4, rounding=ROUND_HALF_UP)
                metrics.append(
                    GrowthMetric(
                        table_id=table.table_id,
                        label=row.label,
                        canonical_key=row.canonical_key,
                        from_period=prev_p.label,
                        to_period=curr_p.label,
                        from_value=v_prev,
                        to_value=v_curr,
                        delta=delta,
                        pct_change=pct,
                        period_type=period_type,
                    )
                )
    return metrics


def _safe_div(numerator: Decimal, denominator: Decimal) -> Decimal | None:
    if denominator == 0:
        return None
    return (numerator / denominator).quantize(_QUANT_4, rounding=ROUND_HALF_UP)


def _compute_ratios(
    period_order: list[str],
    metrics_by_period: dict[str, dict[str, Decimal]],
) -> list[RatioMetric]:
    ratios: list[RatioMetric] = []

    for period in period_order:
        m = metrics_by_period.get(period, {})

        # Liquidity ratios
        ca = m.get("total_current_assets")
        cl = m.get("total_current_liabilities")
        if ca is not None and cl is not None:
            ratios.append(
                RatioMetric(
                    name="current_ratio",
                    period=period,
                    value=_safe_div(ca, cl),
                    unit="ratio",
                    formula="total_current_assets / total_current_liabilities",
                    components={"total_current_assets": ca, "total_current_liabilities": cl},
                )
            )
            inv = m.get("inventory")
            if inv is not None:
                ratios.append(
                    RatioMetric(
                        name="quick_ratio",
                        period=period,
                        value=_safe_div(ca - inv, cl),
                        unit="ratio",
                        formula="(total_current_assets - inventory) / total_current_liabilities",
                        components={
                            "total_current_assets": ca,
                            "inventory": inv,
                            "total_current_liabilities": cl,
                        },
                    )
                )

        # Leverage ratios
        eq = m.get("total_equity")
        liab = m.get("total_liabilities")
        explicit_debt = m.get("total_debt")
        if explicit_debt is None and ("short_term_debt" in m or "long_term_debt" in m):
            explicit_debt = m.get("short_term_debt", Decimal("0")) + m.get(
                "long_term_debt", Decimal("0")
            )

        if eq is not None:
            if explicit_debt is not None:
                ratios.append(
                    RatioMetric(
                        name="debt_to_equity",
                        period=period,
                        value=_safe_div(explicit_debt, eq),
                        unit="ratio",
                        formula="total_debt / total_equity",
                        components={"total_debt": explicit_debt, "total_equity": eq},
                    )
                )
            elif liab is not None:
                ratios.append(
                    RatioMetric(
                        name="debt_to_equity",
                        period=period,
                        value=_safe_div(liab, eq),
                        unit="ratio",
                        formula="total_liabilities / total_equity",
                        components={"total_liabilities": liab, "total_equity": eq},
                    )
                )

            if liab is not None and explicit_debt is not None:
                ratios.append(
                    RatioMetric(
                        name="liabilities_to_equity",
                        period=period,
                        value=_safe_div(liab, eq),
                        unit="ratio",
                        formula="total_liabilities / total_equity",
                        components={"total_liabilities": liab, "total_equity": eq},
                    )
                )

        # Profitability margins
        rev = m.get("revenue")
        gp = m.get("gross_profit")
        opinc = m.get("operating_income")
        ni = m.get("net_income")

        if rev is not None and rev != 0:
            if gp is not None:
                ratios.append(
                    RatioMetric(
                        name="gross_margin",
                        period=period,
                        value=_safe_div(gp, rev),
                        unit="percent",
                        formula="gross_profit / revenue",
                        components={"gross_profit": gp, "revenue": rev},
                    )
                )
            if opinc is not None:
                ratios.append(
                    RatioMetric(
                        name="operating_margin",
                        period=period,
                        value=_safe_div(opinc, rev),
                        unit="percent",
                        formula="operating_income / revenue",
                        components={"operating_income": opinc, "revenue": rev},
                    )
                )
            if ni is not None:
                ratios.append(
                    RatioMetric(
                        name="net_margin",
                        period=period,
                        value=_safe_div(ni, rev),
                        unit="percent",
                        formula="net_income / revenue",
                        components={"net_income": ni, "revenue": rev},
                    )
                )

        # Returns & cash flow quality
        assets = m.get("total_assets")
        if ni is not None and assets is not None:
            ratios.append(
                RatioMetric(
                    name="return_on_assets",
                    period=period,
                    value=_safe_div(ni, assets),
                    unit="percent",
                    formula="net_income / total_assets",
                    components={"net_income": ni, "total_assets": assets},
                )
            )
        if ni is not None and eq is not None:
            ratios.append(
                RatioMetric(
                    name="return_on_equity",
                    period=period,
                    value=_safe_div(ni, eq),
                    unit="percent",
                    formula="net_income / total_equity",
                    components={"net_income": ni, "total_equity": eq},
                )
            )

        ocf = m.get("operating_cash_flow")
        capex = m.get("capital_expenditures")
        if ocf is not None and capex is not None:
            fcf = ocf - abs(capex)
            ratios.append(
                RatioMetric(
                    name="free_cash_flow",
                    period=period,
                    value=fcf,
                    unit="currency",
                    formula="operating_cash_flow - abs(capital_expenditures)",
                    components={"operating_cash_flow": ocf, "capital_expenditures": capex},
                )
            )
        if ocf is not None and ni is not None and ni > 0:
            ratios.append(
                RatioMetric(
                    name="ocf_to_net_income",
                    period=period,
                    value=_safe_div(ocf, ni),
                    unit="ratio",
                    formula="operating_cash_flow / net_income",
                    components={"operating_cash_flow": ocf, "net_income": ni},
                )
            )

    return ratios


def _detect_anomalies(
    checks: list[IdentityCheck],
    ratios: list[RatioMetric],
    growth: list[GrowthMetric],
    metrics_by_period: dict[str, dict[str, Decimal]],
    config: AuditConfig,
) -> list[Anomaly]:
    anomalies: list[Anomaly] = []

    for chk in checks:
        if not chk.passed:
            anomalies.append(
                Anomaly(
                    code="IDENTITY_CHECK_FAILED",
                    severity=chk.severity,
                    period=chk.period,
                    metric=chk.check_id,
                    message=(
                        f"{chk.description}: expected {format_decimal(chk.expected)}, "
                        f"got {format_decimal(chk.actual)} "
                        f"(diff {format_decimal(chk.difference)})"
                    ),
                    value=chk.difference,
                )
            )

    for period, m in metrics_by_period.items():
        eq = m.get("total_equity")
        if eq is not None and eq < 0:
            anomalies.append(
                Anomaly(
                    code="NEGATIVE_EQUITY",
                    severity="warning",
                    period=period,
                    metric="total_equity",
                    message=f"Total equity is negative ({format_decimal(eq)})",
                    value=eq,
                )
            )
        ni = m.get("net_income")
        ocf = m.get("operating_cash_flow")
        if ni is not None and ocf is not None and ni > 0 and ocf < 0:
            anomalies.append(
                Anomaly(
                    code="CASH_EARNINGS_DIVERGENCE",
                    severity="warning",
                    period=period,
                    metric="operating_cash_flow",
                    message=(
                        f"Positive net income ({format_decimal(ni)}) paired with negative "
                        f"operating cash flow ({format_decimal(ocf)})"
                    ),
                    value=ocf,
                )
            )

    for r in ratios:
        if r.value is None:
            continue
        if r.name == "current_ratio" and r.value < config.min_current_ratio:
            anomalies.append(
                Anomaly(
                    code="LOW_CURRENT_RATIO",
                    severity="warning",
                    period=r.period,
                    metric=r.name,
                    message=(
                        f"Current ratio {format_decimal(r.value)} is below "
                        f"threshold {format_decimal(config.min_current_ratio)}"
                    ),
                    value=r.value,
                )
            )
        elif r.name == "debt_to_equity":
            if r.value < 0:
                anomalies.append(
                    Anomaly(
                        code="NEGATIVE_DEBT_TO_EQUITY",
                        severity="warning",
                        period=r.period,
                        metric=r.name,
                        message=f"Debt-to-equity ratio is negative ({format_decimal(r.value)})",
                        value=r.value,
                    )
                )
            elif r.value > config.max_debt_to_equity:
                anomalies.append(
                    Anomaly(
                        code="HIGH_DEBT_TO_EQUITY",
                        severity="warning",
                        period=r.period,
                        metric=r.name,
                        message=(
                            f"Debt-to-equity ratio {format_decimal(r.value)} exceeds "
                            f"threshold {format_decimal(config.max_debt_to_equity)}"
                        ),
                        value=r.value,
                    )
                )
        elif r.name == "gross_margin":
            if r.value < 0:
                anomalies.append(
                    Anomaly(
                        code="NEGATIVE_GROSS_MARGIN",
                        severity="warning",
                        period=r.period,
                        metric=r.name,
                        message=f"Gross margin is negative ({format_decimal(r.value * 100)}%)",
                        value=r.value,
                    )
                )
            elif r.value > Decimal("1"):
                anomalies.append(
                    Anomaly(
                        code="IMPOSSIBLE_MARGIN",
                        severity="error",
                        period=r.period,
                        metric=r.name,
                        message=(
                            f"Gross margin exceeds 100% ({format_decimal(r.value * 100)}%), "
                            "indicating a sign or extraction error"
                        ),
                        value=r.value,
                    )
                )
        elif r.name == "operating_margin" and r.value > Decimal("1"):
            anomalies.append(
                Anomaly(
                    code="IMPOSSIBLE_MARGIN",
                    severity="error",
                    period=r.period,
                    metric=r.name,
                    message=(
                        f"Operating margin exceeds 100% ({format_decimal(r.value * 100)}%), "
                        "indicating a sign or extraction error"
                    ),
                    value=r.value,
                )
            )

    for g in growth:
        if (
            g.canonical_key in _GROWTH_ANOMALY_KEYS
            and g.pct_change is not None
            and abs(g.pct_change) >= config.growth_anomaly_threshold
        ):
            pct_str = format_decimal((g.pct_change * 100).quantize(Decimal("0.01")))
            anomalies.append(
                Anomaly(
                    code="EXTREME_GROWTH_SWING",
                    severity="warning",
                    period=f"{g.from_period}->{g.to_period}",
                    metric=g.canonical_key or g.label,
                    message=(
                        f"{g.label} changed by {pct_str}% ({g.period_type}) from "
                        f"{format_decimal(g.from_value)} to {format_decimal(g.to_value)}"
                    ),
                    value=g.pct_change,
                )
            )

    return anomalies


def audit_tables(
    tables: list[FinancialTable],
    *,
    source: str = "<input>",
    config: AuditConfig | None = None,
) -> AuditReport:
    """Run accounting checks, subtotal sums, growth rates, ratios, and anomaly detection."""
    cfg = config or AuditConfig()
    checks: list[IdentityCheck] = []

    for table in tables:
        if table.statement_type == "balance_sheet":
            checks.extend(_check_balance_sheet(table, cfg))
        elif table.statement_type == "income_statement":
            checks.extend(_check_income_statement(table, cfg))
        elif table.statement_type == "cash_flow":
            checks.extend(_check_cash_flow(table, cfg))
        checks.extend(_check_subtotals(table, cfg))

    checks.extend(_check_cross_table(tables, cfg))

    period_order, metrics_by_period = _collect_canonical_by_period(tables)
    ratios = _compute_ratios(period_order, metrics_by_period)
    growth = _compute_growth(tables)
    anomalies = _detect_anomalies(checks, ratios, growth, metrics_by_period, cfg)

    checks_passed = sum(1 for c in checks if c.passed)
    checks_failed = len(checks) - checks_passed
    anomalies_error = sum(1 for a in anomalies if a.severity == "error")
    anomalies_warning = sum(1 for a in anomalies if a.severity == "warning")

    passed = all(c.passed or c.severity != "error" for c in checks) and anomalies_error == 0

    summary = AuditSummary(
        tables_extracted=len(tables),
        checks_total=len(checks),
        checks_passed=checks_passed,
        checks_failed=checks_failed,
        ratios_computed=len(ratios),
        growth_metrics_computed=len(growth),
        anomalies_error=anomalies_error,
        anomalies_warning=anomalies_warning,
    )

    return AuditReport(
        source=source,
        tables=tables,
        checks=checks,
        ratios=ratios,
        growth=growth,
        anomalies=anomalies,
        passed=passed,
        summary=summary,
    )
