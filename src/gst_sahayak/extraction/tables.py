"""Turn raw sheet rows into typed, canonical pandas tables (with source row numbers)."""

import re
from dataclasses import dataclass, field

import pandas as pd

from gst_sahayak.core.parsing import (
    is_blank,
    normalize_header,
    parse_amount,
    parse_date,
    parse_period,
)
from gst_sahayak.domain.document_specs import ColumnSpec
from gst_sahayak.domain.enums import Kind
from gst_sahayak.extraction.headers import HeaderMatch

_SUMMARY_ROW = re.compile(r"^\s*(grand\s+)?(sub\s*)?total\b", re.I)
MAX_EXAMPLES = 10


@dataclass
class ParseStats:
    rows_read: int = 0
    summary_rows_skipped: int = 0
    unparsable: dict[str, list[int]] = field(default_factory=dict)  # column -> excel row numbers
    unparsable_counts: dict[str, int] = field(default_factory=dict)

    def record_bad(self, column: str, row_number: int) -> None:
        self.unparsable_counts[column] = self.unparsable_counts.get(column, 0) + 1
        examples = self.unparsable.setdefault(column, [])
        if len(examples) < MAX_EXAMPLES:
            examples.append(row_number)


def _convert(kind: Kind, raw):
    if kind is Kind.TEXT:
        return None if is_blank(raw) else " ".join(str(raw).split())
    if kind is Kind.GSTIN:
        return None if is_blank(raw) else str(raw).strip().upper()
    if kind is Kind.DATE:
        return parse_date(raw)
    if kind is Kind.PERIOD:
        return parse_period(raw)
    return parse_amount(raw)


def extract_table(rows: list[list], header: HeaderMatch,
                  columns: tuple[ColumnSpec, ...]) -> tuple[pd.DataFrame, ParseStats]:
    by_name = {c.name: c for c in columns}
    mapped = [name for name in by_name if name in header.mapping]
    stats = ParseStats()
    records = []
    for idx in range(header.data_start, len(rows)):
        row = rows[idx]
        values = {n: (row[header.mapping[n]] if header.mapping[n] < len(row) else None)
                  for n in mapped}
        if all(is_blank(v) for v in values.values()):
            continue  # blank row, or a template row holding only a serial number
        first = next((str(v) for v in row if not is_blank(v)), "")
        if _SUMMARY_ROW.match(first):
            stats.summary_rows_skipped += 1
            continue
        stats.rows_read += 1
        record = {"_row": idx + 1}
        for name in mapped:
            try:
                record[name] = _convert(by_name[name].kind, values[name])
            except ValueError:
                record[name] = None
                stats.record_bad(name, idx + 1)
        records.append(record)
    return pd.DataFrame.from_records(records, columns=["_row", *mapped]), stats


def extract_metadata(rows: list[list], max_rows: int = 12) -> dict[str, str]:
    """Pull 'GSTIN: ...', 'Legal name: ...', 'Financial Year: ...' style header cells."""
    patterns = {
        "gstin": r"GSTIN\s*:\s*(\S+)",
        "legal_name": r"Legal\s+name\s*:\s*(.+)",
        "financial_year": r"Financial\s+Year\s*:\s*(\d{4}-\d{2})",
        "generated_at": r"Report\s+generated\s+at\s*:\s*(.+)",
    }
    found: dict[str, str] = {}
    for row in rows[:max_rows]:
        for cell in row:
            if is_blank(cell):
                continue
            for key, pattern in patterns.items():
                if key not in found and (m := re.search(pattern, str(cell), re.I)):
                    found[key] = m.group(1).strip()
    return found


def extract_wide(rows: list[list], max_scan: int = 15) -> tuple[pd.DataFrame, ParseStats] | None:
    """Period-indexed wide tables (comparison statement). Returns None if no 'Tax Period' header."""
    start = next((i for i, r in enumerate(rows[:max_scan])
                  if r and normalize_header(r[0]) == "taxperiod"), None)
    if start is None:
        return None
    first_data = None
    for i in range(start + 1, len(rows)):
        try:
            if rows[i] and parse_period(rows[i][0]) is not None:
                first_data = i
                break
        except ValueError:
            continue
    if first_data is None:
        return pd.DataFrame(columns=["_row", "period"]), ParseStats()

    header_rows = rows[start:first_data]
    width = max(len(r) for r in rows[start:])
    last = header_rows[-1] + [None] * (width - len(header_rows[-1]))
    # forward-fill merged group headers, but only across columns that carry a lower-level header
    filled_levels: list[list] = []
    for level_row in header_rows:
        current, filled = None, [None] * width
        for j in range(1, width):
            cell = level_row[j] if j < len(level_row) else None
            if not is_blank(cell):
                current = cell
                filled[j] = cell
            elif not is_blank(last[j]):
                filled[j] = current
        filled_levels.append(filled)

    labels: list[str] = []
    seen: dict[str, int] = {}
    for j in range(1, width):
        parts: list[str] = []
        for filled in filled_levels:
            text = " ".join(str(filled[j]).split()) if not is_blank(filled[j]) else ""
            if text and (not parts or parts[-1] != text):
                parts.append(text)
        label = " | ".join(parts) or f"column_{j}"
        seen[label] = seen.get(label, 0) + 1
        labels.append(label if seen[label] == 1 else f"{label} #{seen[label]}")

    stats = ParseStats()
    records = []
    for idx in range(first_data, len(rows)):
        row = rows[idx]
        if not row or is_blank(row[0]):
            continue
        try:
            period = parse_period(row[0])
        except ValueError:
            stats.summary_rows_skipped += 1  # 'Total' rows etc.
            continue
        stats.rows_read += 1
        record = {"_row": idx + 1, "period": period}
        for j, label in enumerate(labels, start=1):
            raw = row[j] if j < len(row) else None
            try:
                record[label] = parse_amount(raw)
            except ValueError:
                record[label] = None
                stats.record_bad(label, idx + 1)
        records.append(record)
    return pd.DataFrame.from_records(records, columns=["_row", "period", *labels]), stats
