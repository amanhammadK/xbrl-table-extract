"""Pure-Python HTML (including inline XBRL) and Markdown financial table parsers."""

from __future__ import annotations

import contextlib
import re
from dataclasses import dataclass, field
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
from typing import Literal

from fin_table_check.classifier import (
    classify_statement_type,
    is_total_label,
    map_canonical_key,
)
from fin_table_check.models import FinancialTable, SourceFormat, TableRow
from fin_table_check.normalizer import (
    detect_currency_in_text,
    detect_scale_in_text,
    parse_financial_number,
)

InputFormat = Literal["auto", "html", "markdown"]

_PERIOD_CELL_RE = re.compile(
    r"^(?:"
    r"(?:fy\s*)?(?:19|20)\d{2}(?:\s*[eap])?"
    r"|q[1-4]\s*(?:fy\s*)?(?:19|20)?\d{2}"
    r"|(?:19|20)\d{2}\s*q[1-4]"
    r"|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{1,2},?\s+(?:19|20)\d{2}"
    r"|(?:19|20)\d{2}[-/]\d{1,2}[-/]\d{1,2}"
    r"|(?:three|six|nine|twelve)\s+months\s+ended.*"
    r"|(?:year|years|period|quarter|fiscal\s+year)\s+ended.*"
    r"|as\s+of\s+.*"
    r"|ytd\s+(?:19|20)?\d{2}"
    r"|ttm|ltm"
    r")$",
    re.IGNORECASE,
)

_LABEL_HEADER_RE = re.compile(
    r"^(?:|line\s*items?|items?|accounts?|metrics?|description|category|statement|"
    r"particulars|\(?in\s+.*\)?|\(?\$?\s*in\s+.*\)?|usd|eur|gbp)$",
    re.IGNORECASE,
)

_CURRENCY_ONLY_RE = re.compile(r"^(?:US\$|C\$|A\$|\$|€|£|¥|₹)$")
_CLOSE_SUFFIX_ONLY_RE = re.compile(r"^(?:\)|%)$")
_OPEN_PREFIX_ONLY_RE = re.compile(r"^\($")

_PADDING_PX_RE = re.compile(r"(?:padding|margin)-left\s*:\s*(\d+(?:\.\d+)?)\s*(px|pt|em|rem)", re.I)
_TEXT_INDENT_RE = re.compile(r"text-indent\s*:\s*(\d+(?:\.\d+)?)\s*(px|pt|em|rem)", re.I)


@dataclass
class _RawCell:
    text: str = ""
    raw_text_with_ws: str = ""
    is_header: bool = False
    is_row_header: bool = False
    colspan: int = 1
    rowspan: int = 1
    indent_level: int = 0
    is_bold: bool = False
    xbrl_tags: list[str] = field(default_factory=list)
    xbrl_scale: int | None = None
    xbrl_sign: str | None = None
    is_spanned_placeholder: bool = False


@dataclass
class _RawRow:
    cells: list[_RawCell] = field(default_factory=list)
    in_thead: bool = False


@dataclass
class _RawTable:
    caption: str = ""
    context_text: str = ""
    rows: list[_RawRow] = field(default_factory=list)
    has_nested_tables: bool = False


def _style_to_indent(style: str) -> int:
    for regex in (_PADDING_PX_RE, _TEXT_INDENT_RE):
        match = regex.search(style)
        if match:
            amount = float(match.group(1))
            unit = match.group(2).lower()
            px = amount * 16.0 if unit in ("em", "rem") else amount
            if px >= 28:
                return 2
            if px >= 10:
                return 1
    return 0


def _leading_ws_to_indent(raw_text: str) -> int:
    leading = 0
    for ch in raw_text:
        if ch in (" ", "\u00a0"):
            leading += 1
        elif ch == "\t":
            leading += 4
        else:
            break
    if leading >= 4:
        return 2
    if leading >= 2:
        return 1
    return 0


class _HTMLTableExtractor(HTMLParser):
    """Stateful HTMLParser extracting tables, captions, and inline XBRL metadata."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[_RawTable] = []
        self._table_stack: list[_RawTable] = []
        self._in_ignored_tag: int = 0
        self._in_thead: bool = False
        self._in_caption: bool = False
        self._caption_buf: list[str] = []
        self._context_capture_tag: str | None = None
        self._context_buf: list[str] = []
        self._recent_context: list[str] = []
        self._current_row: _RawRow | None = None
        self._current_cell: _RawCell | None = None
        self._cell_text_parts: list[str] = []
        self._bold_depth: int = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}

        if t in ("script", "style"):
            self._in_ignored_tag += 1
            return
        if self._in_ignored_tag > 0:
            return

        if t == "table":
            if self._table_stack:
                self._table_stack[-1].has_nested_tables = True
            ctx = " | ".join(self._recent_context[-3:])
            self._table_stack.append(_RawTable(context_text=ctx))
            return

        if not self._table_stack:
            if (
                t in ("h1", "h2", "h3", "h4", "h5", "h6", "p", "div", "span")
                and self._context_capture_tag is None
            ):
                self._context_capture_tag = t
                self._context_buf = []
            return

        if t == "thead":
            self._in_thead = True
        elif t == "caption":
            self._in_caption = True
            self._caption_buf = []
        elif t == "tr":
            self._current_row = _RawRow(in_thead=self._in_thead)
        elif t in ("td", "th") and self._current_row is not None:
            colspan = self._parse_span(attr_map.get("colspan", "1"))
            rowspan = self._parse_span(attr_map.get("rowspan", "1"))
            scope = attr_map.get("scope", "").lower()
            style = attr_map.get("style", "")
            is_bold = "font-weight" in style.lower() and (
                "bold" in style.lower() or "700" in style or "600" in style
            )
            self._current_cell = _RawCell(
                is_header=(t == "th" and scope != "row"),
                is_row_header=(t == "th" and scope == "row"),
                colspan=colspan,
                rowspan=rowspan,
                indent_level=_style_to_indent(style),
                is_bold=is_bold,
            )
            self._cell_text_parts = []
            self._bold_depth = 0
        elif self._current_cell is not None:
            if t in ("b", "strong"):
                self._bold_depth += 1
                self._current_cell.is_bold = True
            elif t == "br":
                self._cell_text_parts.append(" ")
            elif t in ("ix:nonfraction", "ix:nonnumeric"):
                concept = attr_map.get("name", "").strip()
                if concept:
                    self._current_cell.xbrl_tags.append(concept)
                scale_raw = attr_map.get("scale", "").strip()
                if scale_raw:
                    with contextlib.suppress(ValueError):
                        self._current_cell.xbrl_scale = int(scale_raw)
                sign_raw = attr_map.get("sign", "").strip()
                if sign_raw:
                    self._current_cell.xbrl_sign = sign_raw

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("script", "style"):
            self._in_ignored_tag = max(0, self._in_ignored_tag - 1)
            return
        if self._in_ignored_tag > 0:
            return

        if not self._table_stack:
            if t == self._context_capture_tag:
                text = " ".join("".join(self._context_buf).split())
                if text and len(text) <= 200:
                    self._recent_context.append(text)
                    self._recent_context = self._recent_context[-5:]
                self._context_capture_tag = None
                self._context_buf = []
            return

        if t == "thead":
            self._in_thead = False
        elif t == "caption":
            self._in_caption = False
            self._table_stack[-1].caption = " ".join("".join(self._caption_buf).split())
            self._caption_buf = []
        elif t in ("b", "strong") and self._current_cell is not None:
            self._bold_depth = max(0, self._bold_depth - 1)
        elif t in ("td", "th") and self._current_cell is not None:
            raw_joined = "".join(self._cell_text_parts)
            self._current_cell.raw_text_with_ws = raw_joined
            cleaned = " ".join(raw_joined.replace("\u00a0", " ").split())
            self._current_cell.text = cleaned
            if self._current_cell.indent_level == 0:
                self._current_cell.indent_level = _leading_ws_to_indent(raw_joined)
            if self._current_row is not None:
                self._current_row.cells.append(self._current_cell)
            self._current_cell = None
            self._cell_text_parts = []
        elif t == "tr" and self._current_row is not None:
            if self._current_row.cells:
                self._table_stack[-1].rows.append(self._current_row)
            self._current_row = None
        elif t == "table":
            finished = self._table_stack.pop()
            if finished.rows:
                self.tables.append(finished)
            self._in_thead = False
            self._current_row = None
            self._current_cell = None

    def handle_data(self, data: str) -> None:
        if self._in_ignored_tag > 0:
            return
        if self._in_caption:
            self._caption_buf.append(data)
        elif self._current_cell is not None:
            self._cell_text_parts.append(data)
        elif not self._table_stack and self._context_capture_tag is not None:
            self._context_buf.append(data)

    @staticmethod
    def _parse_span(value: str) -> int:
        try:
            parsed = int(value)
            return max(1, min(parsed, 50))
        except ValueError:
            return 1


def _expand_html_grid(raw_table: _RawTable) -> list[tuple[bool, list[_RawCell]]]:
    """Expand colspan and rowspan attributes into a rectangular 2D cell grid."""
    grid: list[tuple[bool, list[_RawCell]]] = []
    # Maps col_idx -> (remaining_rows, cell_to_propagate, is_header_row)
    active_rowspans: dict[int, tuple[int, _RawCell, bool]] = {}

    for raw_row in raw_table.rows:
        expanded: list[_RawCell] = []
        col = 0

        def fill_rowspans(target: list[_RawCell] = expanded) -> None:
            nonlocal col
            while col in active_rowspans:
                rem, src_cell, src_is_header = active_rowspans[col]
                placeholder = _RawCell(
                    text=src_cell.text if src_is_header else "",
                    is_header=src_cell.is_header,
                    is_spanned_placeholder=True,
                )
                target.append(placeholder)
                if rem <= 1:
                    del active_rowspans[col]
                else:
                    active_rowspans[col] = (rem - 1, src_cell, src_is_header)
                col += 1

        fill_rowspans()
        row_is_header = raw_row.in_thead or all(
            c.is_header for c in raw_row.cells if c.text.strip()
        )

        for cell in raw_row.cells:
            fill_rowspans()
            for offset in range(cell.colspan):
                if offset == 0:
                    placed = cell
                else:
                    placed = _RawCell(
                        text=cell.text if row_is_header else "",
                        is_header=cell.is_header,
                        is_spanned_placeholder=True,
                    )
                expanded.append(placed)
                if cell.rowspan > 1:
                    active_rowspans[col] = (cell.rowspan - 1, placed, row_is_header)
                col += 1

        fill_rowspans()
        grid.append((row_is_header, expanded))

    if not grid:
        return []

    max_cols = max(len(r[1]) for r in grid)
    for _, cells in grid:
        while len(cells) < max_cols:
            cells.append(_RawCell())

    return grid


def _collapse_edgar_columns(
    grid: list[tuple[bool, list[_RawCell]]],
) -> list[tuple[bool, list[_RawCell]]]:
    """Drop blank spacer columns and merge split currency/paren columns common in SEC EDGAR HTML."""
    if not grid:
        return []

    num_cols = len(grid[0][1])
    body_rows_initial = [row for is_hdr, row in grid if not is_hdr]

    # Step 1: Remove entirely empty columns (or columns empty across all body rows,
    # such as SEC EDGAR right-parenthesis spacer columns under a colspan header).
    if body_rows_initial:
        non_empty_cols = [
            c for c in range(num_cols) if any(row[c].text.strip() for row in body_rows_initial)
        ]
    else:
        non_empty_cols = [c for c in range(num_cols) if any(row[c].text.strip() for _, row in grid)]
    grid = [(is_hdr, [row[c] for c in non_empty_cols]) for is_hdr, row in grid]
    if not grid or not grid[0][1]:
        return []

    # Step 2: Merge prefix-only columns ("$", "(") into the next column,
    # and suffix-only columns (")", "%") into the previous column.
    changed = True
    while changed and len(grid[0][1]) > 2:
        changed = False
        ncols = len(grid[0][1])
        body_rows = [row for is_hdr, row in grid if not is_hdr]
        if not body_rows:
            break

        for c in range(1, ncols):
            col_texts = [row[c].text.strip() for row in body_rows if row[c].text.strip()]
            if not col_texts:
                continue

            if c + 1 < ncols and (
                all(_CURRENCY_ONLY_RE.match(t) for t in col_texts)
                or all(_OPEN_PREFIX_ONLY_RE.match(t) for t in col_texts)
            ):
                for _, row in grid:
                    prefix = row[c].text.strip()
                    if prefix and not row[c].is_header:
                        row[c + 1].text = f"{prefix}{row[c + 1].text.strip()}"
                    elif prefix and row[c].is_header and not row[c + 1].text.strip():
                        row[c + 1].text = prefix
                grid = [
                    (is_hdr, [cell for idx, cell in enumerate(row) if idx != c])
                    for is_hdr, row in grid
                ]
                changed = True
                break

            if c - 1 >= 1 and all(_CLOSE_SUFFIX_ONLY_RE.match(t) for t in col_texts):
                for _, row in grid:
                    suffix = row[c].text.strip()
                    if suffix and not row[c].is_header:
                        row[c - 1].text = f"{row[c - 1].text.strip()}{suffix}"
                grid = [
                    (is_hdr, [cell for idx, cell in enumerate(row) if idx != c])
                    for is_hdr, row in grid
                ]
                changed = True
                break

    return grid


def _looks_like_period_cell(text: str) -> bool:
    cleaned = text.strip()
    if not cleaned:
        return False
    return bool(_PERIOD_CELL_RE.match(cleaned))


def _is_header_row(row_is_marked_header: bool, cells: list[_RawCell], row_index: int) -> bool:
    if row_is_marked_header:
        return True
    if row_index > 3:
        return False
    non_empty_right = [c.text.strip() for c in cells[1:] if c.text.strip()]
    if not non_empty_right:
        return False
    first_cell = cells[0].text.strip()
    period_hits = sum(1 for t in non_empty_right if _looks_like_period_cell(t))
    if period_hits >= max(1, len(non_empty_right) // 2) and (
        _LABEL_HEADER_RE.match(first_cell) or period_hits == len(non_empty_right)
    ):
        return True
    # Also treat an initial row with purely non-numeric text headers as a header row.
    if row_index == 0:
        parsed_nums = sum(1 for t in non_empty_right if parse_financial_number(t).value is not None)
        if parsed_nums == 0:
            return True
    return False


def _merge_header_rows(
    header_rows: list[list[_RawCell]], num_value_cols: int
) -> tuple[list[str], str]:
    """Merge multi-row headers into period labels and extra scale/currency context."""
    extra_parts: list[str] = []
    periods: list[str] = []

    for col_offset in range(num_value_cols):
        col_idx = col_offset + 1
        col_pieces: list[str] = []
        for hrow in header_rows:
            if col_idx < len(hrow):
                txt = hrow[col_idx].text.strip()
                if txt and txt not in col_pieces:
                    col_pieces.append(txt)
            if hrow:
                first_txt = hrow[0].text.strip()
                if first_txt:
                    extra_parts.append(first_txt)

        if not col_pieces:
            periods.append(f"Period {col_offset + 1}")
        elif len(col_pieces) == 1:
            periods.append(col_pieces[0])
        else:
            # Prefer concise period token when outer banner is generic ("Year Ended December 31,").
            last = col_pieces[-1]
            if _looks_like_period_cell(last) and any(
                "ended" in p.lower() or "as of" in p.lower() or "in " in p.lower()
                for p in col_pieces[:-1]
            ):
                extra_parts.extend(col_pieces[:-1])
                periods.append(last)
            else:
                periods.append(" ".join(col_pieces))

    return periods, " ".join(extra_parts)


def _build_financial_table(
    *,
    table_id: str,
    title: str,
    context_text: str,
    grid: list[tuple[bool, list[_RawCell]]],
    source_format: SourceFormat,
    apply_scale: bool,
) -> FinancialTable | None:
    if not grid or len(grid[0][1]) < 2:
        return None

    header_rows: list[list[_RawCell]] = []
    body_rows: list[list[_RawCell]] = []

    for idx, (marked_hdr, cells) in enumerate(grid):
        if not body_rows and _is_header_row(marked_hdr, cells, idx):
            header_rows.append(cells)
        else:
            body_rows.append(cells)

    if not body_rows:
        return None

    num_value_cols = len(grid[0][1]) - 1
    periods, header_extra = _merge_header_rows(header_rows, num_value_cols)

    meta_text = " ".join(part for part in (title, context_text, header_extra) if part)
    table_scale, scale_label = detect_scale_in_text(meta_text)
    table_currency = detect_currency_in_text(meta_text)

    parsed_rows: list[TableRow] = []
    detected_currencies: list[str] = []
    inferred_xbrl_scales: list[int] = []

    for r_idx, cells in enumerate(body_rows):
        label_cell = cells[0]
        label = re.sub(r"^(?:\*\*|__|`|_)+|(?:\*\*|__|`|_)+$", "", label_cell.text).strip()
        raw_vals = [c.text for c in cells[1:]]

        # Skip completely empty rows.
        if not label and not any(v.strip() for v in raw_vals):
            continue

        values: list[Decimal | None] = []
        row_currencies: list[str | None] = []
        xbrl_tags: list[str] = list(label_cell.xbrl_tags)

        for val_cell in cells[1:]:
            for tag in val_cell.xbrl_tags:
                if tag not in xbrl_tags:
                    xbrl_tags.append(tag)
            if val_cell.xbrl_scale is not None:
                inferred_xbrl_scales.append(val_cell.xbrl_scale)

            parsed = parse_financial_number(
                val_cell.text,
                xbrl_scale=val_cell.xbrl_scale,
                xbrl_sign=val_cell.xbrl_sign,
                apply_cell_scale=True,
            )
            val = parsed.value
            if val is not None and apply_scale and not parsed.is_percent:
                # Only multiply by table_scale if cell did not already include a K/M/B suffix.
                if parsed.scale == Decimal("1"):
                    val = val * table_scale
                elif val_cell.xbrl_scale is not None and parsed.scale == (
                    Decimal(10) ** Decimal(val_cell.xbrl_scale)
                ):
                    val = val * parsed.scale

            values.append(val)
            row_currencies.append(parsed.currency)
            if parsed.currency:
                detected_currencies.append(parsed.currency)

        has_any_numeric = any(v is not None for v in values)
        has_any_dash = any(
            parse_financial_number(c.text).is_dash and c.text.strip() for c in cells[1:]
        )
        is_section = bool(label) and not has_any_numeric and not has_any_dash
        canonical = None if is_section else map_canonical_key(label, xbrl_tags)
        total_flag = (not is_section) and (
            is_total_label(label)
            or (
                label_cell.is_bold
                and canonical
                in {
                    "total_assets",
                    "total_current_assets",
                    "total_non_current_assets",
                    "total_liabilities",
                    "total_current_liabilities",
                    "total_non_current_liabilities",
                    "total_equity",
                    "total_liabilities_and_equity",
                    "gross_profit",
                    "operating_income",
                    "net_income",
                    "operating_cash_flow",
                    "investing_cash_flow",
                    "financing_cash_flow",
                    "net_change_in_cash",
                }
            )
        )

        parsed_rows.append(
            TableRow(
                index=r_idx,
                label=label,
                values=values,
                raw_cells=[c.text for c in cells],
                indent_level=label_cell.indent_level,
                is_section_header=is_section,
                is_total=total_flag,
                canonical_key=canonical,
                xbrl_tags=xbrl_tags,
                currencies=row_currencies,
            )
        )

    # Reject tables that contain zero numeric values across all rows (e.g., pure prose tables).
    numeric_cells = sum(1 for row in parsed_rows for v in row.values if v is not None)
    if numeric_cells == 0:
        return None

    if table_currency is None and detected_currencies:
        table_currency = detected_currencies[0]

    # Infer scale from iXBRL scale attributes when caption did not specify scale.
    if table_scale == Decimal("1") and inferred_xbrl_scales:
        dominant_scale = max(set(inferred_xbrl_scales), key=inferred_xbrl_scales.count)
        scale_map = {3: "thousands", 6: "millions", 9: "billions", 12: "trillions"}
        if dominant_scale in scale_map:
            table_scale = Decimal(10) ** Decimal(dominant_scale)
            scale_label = scale_map[dominant_scale]

    if not title:
        # Fallback to last non-empty piece of context text.
        ctx_parts = [p.strip() for p in context_text.split("|") if p.strip()]
        title = ctx_parts[0] if ctx_parts else f"Table {table_id}"

    statement_type = classify_statement_type(f"{title} {context_text}", parsed_rows)

    return FinancialTable(
        table_id=table_id,
        title=title,
        statement_type=statement_type,
        periods=periods,
        currency=table_currency,
        scale_multiplier=table_scale,
        scale_label=scale_label,
        rows=parsed_rows,
        source_format=source_format,
    )


def parse_html(html_text: str, *, apply_scale: bool = False) -> list[FinancialTable]:
    """Extract normalized financial statement tables from HTML or inline XBRL markup."""
    extractor = _HTMLTableExtractor()
    extractor.feed(html_text)
    extractor.close()

    results: list[FinancialTable] = []
    table_num = 1
    for raw_table in extractor.tables:
        if raw_table.has_nested_tables and len(raw_table.rows) <= 2:
            continue
        grid = _expand_html_grid(raw_table)
        grid = _collapse_edgar_columns(grid)
        title = raw_table.caption
        if not title and raw_table.context_text:
            pieces = [p.strip() for p in raw_table.context_text.split("|") if p.strip()]
            # Prefer a heading-like piece that is not solely "(in millions)".
            for piece in reversed(pieces):
                if not re.match(
                    r"^\(?[\$€£¥]?\s*in\s+(?:thousands|millions|billions)\)?$", piece, re.I
                ):
                    title = piece
                    break
        table = _build_financial_table(
            table_id=f"table_{table_num}",
            title=title,
            context_text=raw_table.context_text,
            grid=grid,
            source_format="html",
            apply_scale=apply_scale,
        )
        if table is not None:
            results.append(table)
            table_num += 1
    return results


_MD_SEPARATOR_CELL_RE = re.compile(r"^:?-{2,}:?$")


def _split_md_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith(r"\|"):
        stripped = stripped[:-1]
    parts = re.split(r"(?<!\\)\|", stripped)
    return [p.replace(r"\|", "|") for p in parts]


def _is_md_separator_line(line: str) -> bool:
    if "|" not in line:
        return False
    cells = [c.strip() for c in _split_md_row(line)]
    return len(cells) >= 2 and all(_MD_SEPARATOR_CELL_RE.match(c) for c in cells)


def parse_markdown(md_text: str, *, apply_scale: bool = False) -> list[FinancialTable]:
    """Extract normalized financial statement tables from Markdown pipe tables."""
    lines = md_text.splitlines()
    results: list[FinancialTable] = []
    table_num = 1
    in_code_fence = False
    recent_headings: list[str] = []
    recent_notes: list[str] = []

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_code_fence = not in_code_fence
            i += 1
            continue
        if in_code_fence:
            i += 1
            continue

        # Check for Markdown table starting at line i (header) and i+1 (separator).
        if "|" in line and i + 1 < len(lines) and _is_md_separator_line(lines[i + 1]):
            header_cells = _split_md_row(line)
            num_cols = len(header_cells)
            grid: list[tuple[bool, list[_RawCell]]] = [
                (
                    True,
                    [_RawCell(text=c.strip(), is_header=True) for c in header_cells],
                )
            ]
            i += 2
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                raw_parts = _split_md_row(lines[i])
                if len(raw_parts) < num_cols:
                    raw_parts.extend([""] * (num_cols - len(raw_parts)))
                elif len(raw_parts) > num_cols:
                    raw_parts = raw_parts[:num_cols]

                row_cells: list[_RawCell] = []
                for c_idx, part in enumerate(raw_parts):
                    raw_part = part
                    clean_part = part.strip()
                    is_bold = clean_part.startswith("**") and clean_part.endswith("**")
                    indent = 0
                    if c_idx == 0:
                        # Measure leading spaces inside cell 0 beyond the space after '|'.
                        inner = raw_part[1:] if raw_part.startswith(" ") else raw_part
                        indent = _leading_ws_to_indent(inner)
                    row_cells.append(
                        _RawCell(
                            text=clean_part,
                            raw_text_with_ws=raw_part,
                            indent_level=indent,
                            is_bold=is_bold,
                        )
                    )
                grid.append((False, row_cells))
                i += 1

            title = recent_headings[-1] if recent_headings else ""
            context_text = " | ".join(recent_headings[-1:] + recent_notes[-2:])
            table = _build_financial_table(
                table_id=f"table_{table_num}",
                title=title,
                context_text=context_text,
                grid=grid,
                source_format="markdown",
                apply_scale=apply_scale,
            )
            if table is not None:
                results.append(table)
                table_num += 1
            recent_notes = []
            continue

        if stripped.startswith("#"):
            heading = stripped.lstrip("#").strip()
            if heading:
                recent_headings.append(heading)
                recent_headings = recent_headings[-3:]
                recent_notes = []
        elif stripped and len(stripped) <= 180:
            recent_notes.append(stripped)
            recent_notes = recent_notes[-3:]
        elif not stripped:
            pass

        i += 1

    return results


def detect_input_format(text: str) -> SourceFormat:
    """Heuristically detect whether text is HTML/iXBRL or Markdown."""
    if re.search(r"<table\b", text, re.IGNORECASE):
        return "html"
    return "markdown"


def parse_document(
    text: str,
    *,
    fmt: InputFormat = "auto",
    apply_scale: bool = False,
) -> list[FinancialTable]:
    """Parse financial statement tables from HTML or Markdown text."""
    resolved: SourceFormat = detect_input_format(text) if fmt == "auto" else fmt
    if resolved == "html":
        return parse_html(text, apply_scale=apply_scale)
    if resolved == "markdown":
        return parse_markdown(text, apply_scale=apply_scale)
    raise ValueError(f"Unsupported input format: {fmt!r}")


def parse_file(
    path: str | Path,
    *,
    fmt: InputFormat = "auto",
    apply_scale: bool = False,
) -> list[FinancialTable]:
    """Read a file from disk and extract financial statement tables."""
    file_path = Path(path)
    text = file_path.read_text(encoding="utf-8")
    resolved_fmt: InputFormat = fmt
    if fmt == "auto":
        suffix = file_path.suffix.lower()
        if suffix in (".html", ".htm", ".xhtml", ".xml"):
            resolved_fmt = "html"
        elif suffix in (".md", ".markdown", ".txt"):
            resolved_fmt = detect_input_format(text)
    return parse_document(text, fmt=resolved_fmt, apply_scale=apply_scale)
