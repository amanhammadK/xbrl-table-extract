"""Tests for Decimal numeric normalization, currencies, scales, and formatting."""

from __future__ import annotations

from decimal import Decimal

import pytest

from fin_table_check.normalizer import (
    detect_currency_in_text,
    detect_scale_in_text,
    format_decimal,
    parse_financial_number,
)


@pytest.mark.parametrize(
    ("raw", "expected_val", "expected_currency", "is_paren"),
    [
        ("1,234", Decimal("1234"), None, False),
        ("(1,234)", Decimal("-1234"), None, True),
        ("($1,234.50)", Decimal("-1234.50"), "USD", True),
        ("$(1,234.50)", Decimal("-1234.50"), "USD", True),
        ("€2,500", Decimal("2500"), "EUR", False),
        ("£(450.25)", Decimal("-450.25"), "GBP", True),
        ("1.5M", Decimal("1500000"), None, False),
        ("$2.35B", Decimal("2350000000"), "USD", False),
        ("(450K)", Decimal("-450000"), None, True),
        ("12.5%", Decimal("12.5"), None, False),
        ("(3.2%)", Decimal("-3.2"), None, True),
        ("9,876 (1)", Decimal("9876"), None, False),
        ("4,321*", Decimal("4321"), None, False),
        ("500 USD", Decimal("500"), "USD", False),
        ("-0.00", Decimal("0"), None, False),
    ],
)
def test_parse_financial_number_variants(
    raw: str,
    expected_val: Decimal,
    expected_currency: str | None,
    is_paren: bool,
) -> None:
    parsed = parse_financial_number(raw)
    assert parsed.value == expected_val
    assert parsed.currency == expected_currency
    assert parsed.is_negative_paren is is_paren
    assert parsed.is_dash is False


@pytest.mark.parametrize("raw", ["", "-", "--", "—", "–", "N/A", "nil", "$ —"])
def test_parse_financial_number_dashes_and_blanks(raw: str) -> None:
    parsed = parse_financial_number(raw)
    assert parsed.value is None
    assert parsed.is_dash is True


def test_parse_financial_number_xbrl_sign_and_scale() -> None:
    parsed = parse_financial_number("420", xbrl_scale=6, xbrl_sign="-")
    assert parsed.value == Decimal("-420")
    assert parsed.scale == Decimal("1000000")


def test_detect_scale_and_currency_in_headers() -> None:
    assert detect_scale_in_text("Consolidated Balance Sheets (in millions)") == (
        Decimal("1000000"),
        "millions",
    )
    assert detect_scale_in_text("Amounts in $ thousands") == (Decimal("1000"), "thousands")
    assert detect_scale_in_text("Figures in billions of EUR") == (Decimal("1000000000"), "billions")
    assert detect_scale_in_text("Plain numbers") == (Decimal("1"), "units")

    assert detect_currency_in_text("($ in millions)") == "USD"
    assert detect_currency_in_text("Reported in EUR thousands") == "EUR"
    assert detect_currency_in_text("GBP millions") == "GBP"


def test_format_decimal_avoids_scientific_notation() -> None:
    assert format_decimal(Decimal("1000.00")) == "1000"
    assert format_decimal(Decimal("-0.0")) == "0"
    assert format_decimal(Decimal("0.0005")) == "0.0005"
    assert format_decimal(Decimal("1234500000")) == "1234500000"
