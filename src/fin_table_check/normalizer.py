"""Decimal-exact normalization for financial figures, currencies, and scale units."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from fin_table_check.models import ParsedNumber

CURRENCY_SYMBOLS: dict[str, str] = {
    "$": "USD",
    "US$": "USD",
    "USD": "USD",
    "€": "EUR",
    "EUR": "EUR",
    "£": "GBP",
    "GBP": "GBP",
    "¥": "JPY",
    "JPY": "JPY",
    "C$": "CAD",
    "CAD": "CAD",
    "A$": "AUD",
    "AUD": "AUD",
    "CHF": "CHF",
    "CNY": "CNY",
    "RMB": "CNY",
    "INR": "INR",
    "₹": "INR",
}

SCALE_SUFFIX_MAP: dict[str, Decimal] = {
    "k": Decimal("1000"),
    "thousand": Decimal("1000"),
    "thousands": Decimal("1000"),
    "m": Decimal("1000000"),
    "mm": Decimal("1000000"),
    "mn": Decimal("1000000"),
    "million": Decimal("1000000"),
    "millions": Decimal("1000000"),
    "b": Decimal("1000000000"),
    "bn": Decimal("1000000000"),
    "billion": Decimal("1000000000"),
    "billions": Decimal("1000000000"),
    "t": Decimal("1000000000000"),
    "tn": Decimal("1000000000000"),
    "trillion": Decimal("1000000000000"),
    "trillions": Decimal("1000000000000"),
}

_DASH_TOKENS = {
    "",
    "-",
    "--",
    "---",
    "\u2014",  # em dash
    "\u2013",  # en dash
    "\u2212",  # minus sign
    "n/a",
    "na",
    "n.a.",
    "nm",
    "n/m",
    "nil",
    "none",
}

# Matches currency symbol or 3-letter ISO code at start or end of numeric text.
_PREFIX_CURRENCY_RE = re.compile(
    r"^(US\$|C\$|A\$|\$|€|£|¥|₹|(?:USD|EUR|GBP|JPY|CAD|AUD|CHF|CNY|RMB|INR)\b)\s*",
    re.IGNORECASE,
)
_SUFFIX_CURRENCY_RE = re.compile(
    r"\s*(USD|EUR|GBP|JPY|CAD|AUD|CHF|CNY|RMB|INR)\b$",
    re.IGNORECASE,
)

# Trailing footnote markers like "1,234 (1)", "1,234 [2]", "1,234*", "1,234†".
_TRAILING_FOOTNOTE_RE = re.compile(r"(?:\s*(?:\[\d+\]|\(\d+\)|[*†‡§]+))+$")

# Core number with optional sign, commas, decimal, and optional scale suffix or %.
_NUMBER_RE = re.compile(
    r"^([+-]?)"
    r"(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)"
    r"\s*"
    r"(%|trillions?|billions?|millions?|thousands?|tn|bn|mm|mn|t|b|m|k)?$",
    re.IGNORECASE,
)

_SCALE_HEADER_PATTERNS: list[tuple[re.Pattern[str], Decimal, str]] = [
    (
        re.compile(r"\bin\s+(?:[\$€£¥]?\s*)?trillions?\b", re.IGNORECASE),
        Decimal("1000000000000"),
        "trillions",
    ),
    (
        re.compile(r"\bin\s+(?:[\$€£¥]?\s*)?billions?\b", re.IGNORECASE),
        Decimal("1000000000"),
        "billions",
    ),
    (
        re.compile(
            r"(?:\bin\s+(?:[\$€£¥]?\s*)?millions?\b|\(\s*[\$€£¥]?\s*millions?\s*\)|\$m\b)",
            re.IGNORECASE,
        ),
        Decimal("1000000"),
        "millions",
    ),
    (
        re.compile(
            r"(?:\bin\s+(?:[\$€£¥]?\s*)?thousands?\b|\(\s*[\$€£¥]?\s*thousands?\s*\)|\$000s?\b|\b000s\b)",
            re.IGNORECASE,
        ),
        Decimal("1000"),
        "thousands",
    ),
]


def format_decimal(value: Decimal) -> str:
    """Format a Decimal without scientific notation or negative zero."""
    if value == 0:
        return "0"
    normalized = value.normalize()
    sign, digits, exponent = normalized.as_tuple()
    if not isinstance(exponent, int):
        return str(value)
    if exponent >= 0:
        text = "".join(str(d) for d in digits) + ("0" * exponent)
    else:
        digit_str = "".join(str(d) for d in digits)
        split_at = len(digit_str) + exponent
        if split_at > 0:
            text = f"{digit_str[:split_at]}.{digit_str[split_at:]}"
        else:
            text = f"0.{'0' * (-split_at)}{digit_str}"
    return f"-{text}" if sign else text


def detect_currency_in_text(text: str) -> str | None:
    """Extract a currency ISO code from a table caption, header, or cell."""
    if not text:
        return None
    for token, code in (
        ("US$", "USD"),
        ("C$", "CAD"),
        ("A$", "AUD"),
        ("$", "USD"),
        ("€", "EUR"),
        ("£", "GBP"),
        ("¥", "JPY"),
        ("₹", "INR"),
    ):
        if token in text:
            return code
    iso_match = re.search(r"\b(USD|EUR|GBP|JPY|CAD|AUD|CHF|CNY|RMB|INR)\b", text, re.IGNORECASE)
    if iso_match:
        return CURRENCY_SYMBOLS[iso_match.group(1).upper()]
    return None


def detect_scale_in_text(text: str) -> tuple[Decimal, str]:
    """Detect a table-level scale factor from caption or header context."""
    if not text:
        return Decimal("1"), "units"
    for pattern, multiplier, label in _SCALE_HEADER_PATTERNS:
        if pattern.search(text):
            return multiplier, label
    return Decimal("1"), "units"


def _strip_currency(text: str) -> tuple[str, str | None]:
    currency: str | None = None
    cleaned = text.strip()

    prefix_match = _PREFIX_CURRENCY_RE.match(cleaned)
    if prefix_match:
        token = prefix_match.group(1)
        currency = CURRENCY_SYMBOLS.get(token) or CURRENCY_SYMBOLS.get(token.upper())
        cleaned = cleaned[prefix_match.end() :].strip()

    suffix_match = _SUFFIX_CURRENCY_RE.search(cleaned)
    if suffix_match:
        token = suffix_match.group(1).upper()
        if currency is None:
            currency = CURRENCY_SYMBOLS.get(token)
        cleaned = cleaned[: suffix_match.start()].strip()

    return cleaned, currency


def parse_financial_number(
    raw: str,
    *,
    xbrl_scale: int | None = None,
    xbrl_sign: str | None = None,
    apply_cell_scale: bool = True,
) -> ParsedNumber:
    """Parse a financial table cell into an exact Decimal with currency and scale metadata.

    Handles:
    - Parenthetical negatives: ``(1,234)``, ``($1,234.50)``, ``$(1,234)``
    - Scale suffixes: ``1.5M``, ``2.3B``, ``450K``, ``12.4MM``, ``3.1bn``
    - Currency symbols and ISO codes: ``$``, ``€``, ``£``, ``¥``, ``USD``, ``EUR``
    - Percentages: ``42.5%``, ``(3.2%)``
    - Accounting dashes and blanks: ``-``, ``—``, ``–``, ``N/A``
    - Inline XBRL ``scale`` and ``sign`` overrides when provided
    """
    cleaned = raw.replace("\u00a0", " ").replace("\u2009", " ").strip()
    cleaned = cleaned.replace("\u2212", "-")

    # Strip surrounding Markdown emphasis/code markers if present.
    cleaned = re.sub(r"^(?:\*\*|__|`|_)+|(?:\*\*|__|`|_)+$", "", cleaned).strip()

    if cleaned.lower() in _DASH_TOKENS:
        return ParsedNumber(raw=raw, value=None, is_dash=True)

    # Remove trailing footnote markers such as "1,234 (1)" or "1,234*".
    # Guard against stripping an entire parenthetical number like "(1)".
    if not (cleaned.startswith("(") and cleaned.endswith(")")):
        cleaned = _TRAILING_FOOTNOTE_RE.sub("", cleaned).strip()

    currency: str | None = None
    cleaned, cur_outer = _strip_currency(cleaned)
    if cur_outer:
        currency = cur_outer

    # Detect accounting parenthetical negative: "(1,234)" or "($1,234.5M)".
    is_negative_paren = False
    if cleaned.startswith("(") and cleaned.endswith(")"):
        inner = cleaned[1:-1].strip()
        if inner:
            is_negative_paren = True
            cleaned = inner
            cleaned, cur_inner = _strip_currency(cleaned)
            if cur_inner and currency is None:
                currency = cur_inner

    # Re-check dash inside currency-only cells like "$ —" or "$ -".
    if cleaned.lower() in _DASH_TOKENS:
        return ParsedNumber(raw=raw, value=None, currency=currency, is_dash=True)

    # Collapse internal spaces after sign (e.g. "- 1,234").
    cleaned = re.sub(r"^([+-])\s+", r"\1", cleaned)

    match = _NUMBER_RE.match(cleaned)
    if not match:
        return ParsedNumber(raw=raw, value=None, currency=currency)

    sign_str, num_str, suffix = match.groups()
    num_compact = num_str.replace(",", "")
    try:
        value = Decimal(num_compact)
    except InvalidOperation:
        return ParsedNumber(raw=raw, value=None, currency=currency)

    if sign_str == "-":
        value = -value
    if is_negative_paren:
        value = -abs(value)
    if xbrl_sign == "-" and value > 0:
        value = -value

    is_percent = False
    cell_scale = Decimal("1")
    if suffix:
        suffix_lower = suffix.lower()
        if suffix_lower == "%":
            is_percent = True
        elif suffix_lower in SCALE_SUFFIX_MAP:
            cell_scale = SCALE_SUFFIX_MAP[suffix_lower]
            if apply_cell_scale:
                value = value * cell_scale

    if xbrl_scale is not None and not is_percent and cell_scale == Decimal("1"):
        # Note: table-level scale vs cell-level xbrl scale:
        # store scale factor metadata; callers decide whether to expand full units.
        cell_scale = Decimal(10) ** Decimal(xbrl_scale)

    if value == 0:
        value = Decimal("0")

    return ParsedNumber(
        raw=raw,
        value=value,
        currency=currency,
        scale=cell_scale,
        is_percent=is_percent,
        is_negative_paren=is_negative_paren,
        is_dash=False,
    )
