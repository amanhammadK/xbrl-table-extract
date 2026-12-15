"""Canonical financial statement classification and line-item mapping."""

from __future__ import annotations

import re

from fin_table_check.models import StatementType, TableRow

# Mapping from XBRL local concept names (lowercased) to canonical keys.
XBRL_CONCEPT_MAP: dict[str, str] = {
    # Balance Sheet - Assets
    "cashandcashequivalentsatcarryingvalue": "cash_and_equivalents",
    "cashcashequivalentsrestrictedcashandrestrictedcashequivalents": "cash_and_equivalents",
    "cashandcashequivalents": "cash_and_equivalents",
    "shortterminvestments": "short_term_investments",
    "marketablesecuritiescurrent": "short_term_investments",
    "accountsreceivablenetcurrent": "accounts_receivable",
    "accountsreceivablenet": "accounts_receivable",
    "inventorynet": "inventory",
    "inventories": "inventory",
    "assetscurrent": "total_current_assets",
    "currentassets": "total_current_assets",
    "propertyplantandequipmentnet": "property_plant_equipment",
    "goodwill": "goodwill",
    "intangibleassetsnetexcludinggoodwill": "intangible_assets",
    "assetsnoncurrent": "total_non_current_assets",
    "noncurrentassets": "total_non_current_assets",
    "assets": "total_assets",
    # Balance Sheet - Liabilities & Equity
    "accountspayablecurrent": "accounts_payable",
    "shorttermborrowings": "short_term_debt",
    "debtcurrent": "short_term_debt",
    "longtermdebtcurrent": "short_term_debt",
    "liabilitiescurrent": "total_current_liabilities",
    "currentliabilities": "total_current_liabilities",
    "longtermdebt": "long_term_debt",
    "longtermdebtnoncurrent": "long_term_debt",
    "liabilitiesnoncurrent": "total_non_current_liabilities",
    "noncurrentliabilities": "total_non_current_liabilities",
    "liabilities": "total_liabilities",
    "retainedearningsaccumulateddeficit": "retained_earnings",
    "stockholdersequity": "total_equity",
    "stockholdersequityincludingportionattributabletononcontrollinginterest": "total_equity",
    "equity": "total_equity",
    "liabilitiesandstockholdersequity": "total_liabilities_and_equity",
    "equityandliabilities": "total_liabilities_and_equity",
    # Income Statement
    "revenues": "revenue",
    "revenuefromcontractwithcustomerexcludingassessedtax": "revenue",
    "salesrevenuenet": "revenue",
    "costofgoodsandservicessold": "cost_of_revenue",
    "costofrevenue": "cost_of_revenue",
    "costofsales": "cost_of_revenue",
    "grossprofit": "gross_profit",
    "researchanddevelopmentexpense": "research_and_development",
    "sellinggeneralandadministrativeexpense": "selling_general_admin",
    "operatingexpenses": "total_operating_expenses",
    "operatingincomeloss": "operating_income",
    "interestexpense": "interest_expense",
    "incomelossfromcontinuingoperationsbeforeincometaxesextraordinaryitemsnoncontrollinginterest": (
        "income_before_tax"
    ),
    "incometaxexpensebenefit": "income_tax_expense",
    "netincomeloss": "net_income",
    "profitloss": "net_income",
    # Cash Flow Statement
    "netcashprovidedbyusedinoperatingactivities": "operating_cash_flow",
    "paymentstoacquirepropertyplantandequipment": "capital_expenditures",
    "netcashprovidedbyusedininvestingactivities": "investing_cash_flow",
    "netcashprovidedbyusedinfinancingactivities": "financing_cash_flow",
    "effectofexchangerateoncashcashequivalentsrestrictedcashandrestrictedcashequivalents": (
        "fx_effect_on_cash"
    ),
    (
        "cashcashequivalentsrestrictedcashandrestrictedcashequivalents"
        "periodincreasedecreaseincludingexchangerateeffect"
    ): "net_change_in_cash",
}

# Ordered regex rules for natural-language financial line items.
# More specific patterns appear before broader ones.
LABEL_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # Balance sheet totals and subtotals
    (
        re.compile(
            r"^(?:total\s+)?liabilities\s+and\s+(?:stockholders['’]?|shareholders['’]?|owners['’]?|total\s+)?equity$"
        ),
        "total_liabilities_and_equity",
    ),
    (
        re.compile(
            r"^(?:total\s+)?(?:stockholders['’]?|shareholders['’]?|owners['’]?)\s+equity$|^total\s+equity$"
        ),
        "total_equity",
    ),
    (re.compile(r"^total\s+current\s+assets$"), "total_current_assets"),
    (
        re.compile(r"^total\s+(?:non[-\s]?current|long[-\s]?term)\s+assets$"),
        "total_non_current_assets",
    ),
    (re.compile(r"^total\s+assets$"), "total_assets"),
    (re.compile(r"^total\s+current\s+liabilities$"), "total_current_liabilities"),
    (
        re.compile(r"^total\s+(?:non[-\s]?current|long[-\s]?term)\s+liabilities$"),
        "total_non_current_liabilities",
    ),
    (re.compile(r"^total\s+liabilities$"), "total_liabilities"),
    # Balance sheet line items
    (
        re.compile(r"^cash\s+and\s+cash\s+equivalents(?:\s+at\s+end\s+of\s+(?:year|period))?$"),
        "cash_and_equivalents",
    ),
    (
        re.compile(r"^(?:short[-\s]?term\s+investments|marketable\s+securities)$"),
        "short_term_investments",
    ),
    (re.compile(r"^(?:accounts|trade)\s+receivable(?:s)?(?:,?\s*net)?$"), "accounts_receivable"),
    (re.compile(r"^inventor(?:y|ies)(?:,?\s*net)?$"), "inventory"),
    (
        re.compile(r"^property(?:,?\s*plant)?\s+and\s+equipment(?:,?\s*net)?$"),
        "property_plant_equipment",
    ),
    (re.compile(r"^goodwill$"), "goodwill"),
    (re.compile(r"^intangible\s+assets(?:,?\s*net)?$"), "intangible_assets"),
    (re.compile(r"^(?:accounts|trade)\s+payable(?:s)?$"), "accounts_payable"),
    (
        re.compile(
            r"^(?:short[-\s]?term\s+(?:debt|borrowings)|current\s+(?:portion\s+of\s+)?(?:long[-\s]?term\s+)?debt)$"
        ),
        "short_term_debt",
    ),
    (
        re.compile(r"^(?:long[-\s]?term\s+(?:debt|borrowings)|non[-\s]?current\s+debt)$"),
        "long_term_debt",
    ),
    (re.compile(r"^total\s+debt$"), "total_debt"),
    (
        re.compile(r"^retained\s+earnings(?:\s*/\s*accumulated\s+deficit)?$"),
        "retained_earnings",
    ),
    # Cash flow statement lines (matched before income statement / generic cash lines)
    (
        re.compile(
            r"^(?:net\s+)?cash\s+(?:provided\s+by|flows?\s+from|used\s+in)\s+operating\s+activities$|^operating\s+cash\s+flow$"
        ),
        "operating_cash_flow",
    ),
    (
        re.compile(
            r"^(?:net\s+)?cash\s+(?:provided\s+by|flows?\s+from|used\s+in)\s+investing\s+activities$|^investing\s+cash\s+flow$"
        ),
        "investing_cash_flow",
    ),
    (
        re.compile(
            r"^(?:net\s+)?cash\s+(?:provided\s+by|flows?\s+from|used\s+in)\s+financing\s+activities$|^financing\s+cash\s+flow$"
        ),
        "financing_cash_flow",
    ),
    (
        re.compile(
            r"^(?:capital\s+expenditures?|capex|purchases?\s+of\s+property(?:,?\s*plant)?\s+and\s+equipment)$"
        ),
        "capital_expenditures",
    ),
    (
        re.compile(
            r"^effect\s+of\s+(?:foreign\s+)?(?:exchange|currency)\s+rate(?:\s+changes)?\s+on\s+cash"
        ),
        "fx_effect_on_cash",
    ),
    (
        re.compile(
            r"^(?:net\s+(?:increase|decrease|change)\s+(?:\(decrease\)\s+)?in\s+cash(?:\s+and\s+cash\s+equivalents)?)$"
        ),
        "net_change_in_cash",
    ),
    (
        re.compile(
            r"^(?:cash(?:\s+and\s+cash\s+equivalents)?\s+at\s+beginning\s+of\s+(?:year|period)|beginning\s+cash(?:\s+and\s+cash\s+equivalents)?)$"
        ),
        "beginning_cash",
    ),
    (
        re.compile(
            r"^(?:cash(?:\s+and\s+cash\s+equivalents)?\s+at\s+end\s+of\s+(?:year|period)|ending\s+cash(?:\s+and\s+cash\s+equivalents)?)$"
        ),
        "ending_cash",
    ),
    # Income statement lines
    (
        re.compile(r"^(?:total\s+)?(?:net\s+)?(?:revenues?|sales|turnover)$"),
        "revenue",
    ),
    (
        re.compile(r"^cost\s+of\s+(?:revenues?|sales|goods\s+sold)|^cogs$"),
        "cost_of_revenue",
    ),
    (re.compile(r"^gross\s+(?:profit|margin)$"), "gross_profit"),
    (re.compile(r"^research\s+and\s+development(?:\s+expenses?)?$"), "research_and_development"),
    (
        re.compile(r"^selling,?\s+general\s+and\s+administrative(?:\s+expenses?)?$|^sg&a$"),
        "selling_general_admin",
    ),
    (re.compile(r"^total\s+operating\s+expenses$"), "total_operating_expenses"),
    (
        re.compile(r"^(?:operating\s+(?:income|profit|loss)|income\s+from\s+operations|ebit)$"),
        "operating_income",
    ),
    (re.compile(r"^interest\s+expense(?:,?\s*net)?$"), "interest_expense"),
    (
        re.compile(
            r"^(?:income|earnings|profit)\s+before\s+(?:income\s+)?taxes?$|^pre[-\s]?tax\s+income$|^ebt$"
        ),
        "income_before_tax",
    ),
    (
        re.compile(r"^(?:provision\s+for\s+)?income\s+tax(?:es|\s+expense)?$"),
        "income_tax_expense",
    ),
    (
        re.compile(r"^net\s+(?:income|earnings|profit|loss)(?:\s+\(loss\))?$"),
        "net_income",
    ),
]

_BALANCE_SHEET_KEYS = {
    "total_assets",
    "total_current_assets",
    "total_non_current_assets",
    "total_liabilities",
    "total_current_liabilities",
    "total_non_current_liabilities",
    "total_equity",
    "total_liabilities_and_equity",
    "accounts_receivable",
    "inventory",
    "accounts_payable",
    "retained_earnings",
}

_INCOME_STATEMENT_KEYS = {
    "revenue",
    "cost_of_revenue",
    "gross_profit",
    "total_operating_expenses",
    "operating_income",
    "income_before_tax",
    "income_tax_expense",
    "net_income",
}

_CASH_FLOW_KEYS = {
    "operating_cash_flow",
    "investing_cash_flow",
    "financing_cash_flow",
    "capital_expenditures",
    "net_change_in_cash",
    "beginning_cash",
    "ending_cash",
    "fx_effect_on_cash",
}

_TOTAL_LABEL_RE = re.compile(
    r"^(?:total\b|sub[-\s]?total\b|net\s+(?:cash|increase|decrease|change)\b|"
    r"gross\s+profit\b|operating\s+income\b|income\s+from\s+operations\b|"
    r"income\s+before\s+(?:income\s+)?tax|net\s+(?:income|loss|earnings)\b)",
    re.IGNORECASE,
)


def normalize_label(label: str) -> str:
    """Normalize a financial row label for canonical matching."""
    text = label.replace("\u00a0", " ").strip().lower()
    # Strip markdown emphasis and trailing colons or footnote markers like (1), [2], *.
    text = re.sub(r"[*_`]+", "", text)
    text = re.sub(r"\s*(?:\[\d+\]|\(\d+\)|[†‡§]+)\s*$", "", text)
    text = text.rstrip(":").strip()
    text = re.sub(r"\s+", " ", text)
    return text


def is_total_label(label: str) -> bool:
    """Return True if a row label represents a total or subtotal line."""
    norm = normalize_label(label)
    return bool(_TOTAL_LABEL_RE.match(norm))


def map_canonical_key(label: str, xbrl_tags: list[str] | None = None) -> str | None:
    """Map a row label or inline XBRL concept tag to a canonical accounting key."""
    if xbrl_tags:
        for tag in xbrl_tags:
            local_name = tag.split(":")[-1].strip().lower()
            if local_name in XBRL_CONCEPT_MAP:
                return XBRL_CONCEPT_MAP[local_name]

    norm = normalize_label(label)
    if not norm:
        return None

    for pattern, canonical_key in LABEL_PATTERNS:
        if pattern.match(norm):
            return canonical_key
    return None


def classify_statement_type(title: str, rows: list[TableRow]) -> StatementType:
    """Classify a table as balance_sheet, income_statement, cash_flow, or unknown."""
    title_lower = title.lower()
    keys = {row.canonical_key for row in rows if row.canonical_key}

    bs_score = len(keys & _BALANCE_SHEET_KEYS)
    is_score = len(keys & _INCOME_STATEMENT_KEYS)
    cf_score = len(keys & _CASH_FLOW_KEYS)

    if any(
        phrase in title_lower
        for phrase in ("balance sheet", "financial position", "assets and liabilities")
    ):
        bs_score += 3
    if any(
        phrase in title_lower
        for phrase in (
            "income statement",
            "statement of operations",
            "statements of operations",
            "statement of income",
            "statements of income",
            "profit and loss",
            "comprehensive income",
        )
    ):
        is_score += 3
    if any(phrase in title_lower for phrase in ("cash flow", "cash flows", "statement of cash")):
        cf_score += 3

    best_score = max(bs_score, is_score, cf_score)
    if best_score == 0:
        return "unknown"
    if cf_score == best_score and cf_score >= 2:
        return "cash_flow"
    if bs_score == best_score and bs_score >= 2:
        return "balance_sheet"
    if is_score == best_score and is_score >= 2:
        return "income_statement"
    if bs_score > is_score and bs_score > cf_score:
        return "balance_sheet"
    if is_score > bs_score and is_score > cf_score:
        return "income_statement"
    if cf_score > bs_score and cf_score > is_score:
        return "cash_flow"
    return "unknown"
