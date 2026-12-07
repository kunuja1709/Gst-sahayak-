"""Low-level file readers: Excel/CSV rows and PDF header facts."""

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from gst_sahayak.core.exceptions import GSTSahayakError


class UnreadableFileError(GSTSahayakError):
    pass


def _read_csv_rows(path: Path) -> list[list]:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            with path.open(newline="", encoding=encoding) as fh:
                return [list(r) for r in csv.reader(fh)]
        except UnicodeDecodeError:
            continue
    raise UnreadableFileError("CSV file encoding not recognised.")


def read_preview(path: Path, max_rows: int = 30) -> dict[str, list[list]]:
    """First rows of every sheet (cheap even for very large workbooks)."""
    suffix = path.suffix.lower()
    try:
        if suffix == ".csv":
            return {"csv": _read_csv_rows(path)[:max_rows]}
        if suffix == ".xlsx":
            from openpyxl import load_workbook

            wb = load_workbook(path, read_only=True, data_only=True)
            try:
                return {
                    ws.title: [list(r) for r in ws.iter_rows(max_row=max_rows, values_only=True)]
                    for ws in wb.worksheets
                }
            finally:
                wb.close()
        frames = pd.read_excel(path, sheet_name=None, header=None, dtype=object, nrows=max_rows)
        return {name: df.values.tolist() for name, df in frames.items()}
    except UnreadableFileError:
        raise
    except Exception as exc:  # noqa: BLE001 - corrupt/locked/password-protected files
        raise UnreadableFileError(f"Cannot open file: {exc}") from exc


def read_sheet_rows(path: Path, sheet: str) -> list[list]:
    """All rows of one sheet as lists of raw cell values."""
    try:
        if path.suffix.lower() == ".csv":
            return _read_csv_rows(path)
        df = pd.read_excel(path, sheet_name=sheet, header=None, dtype=object)
        return df.values.tolist()
    except Exception as exc:  # noqa: BLE001
        raise UnreadableFileError(f"Cannot read sheet '{sheet}': {exc}") from exc


# ----------------------------------------------------------------------------
# PDF
# ----------------------------------------------------------------------------
_GSTIN_ANY = r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]"


@dataclass
class PdfFacts:
    pages: int
    has_text: bool
    text: str = ""
    financial_year: str | None = None
    gstin: str | None = None
    legal_name: str | None = None
    arn: str | None = None
    extra: dict = field(default_factory=dict)


def _normalise_fy(raw: str) -> str:
    start, end = re.split(r"\s*-\s*", raw.strip())
    return f"{start}-{end[-2:]}"


def read_pdf_facts(path: Path, pages_to_read: int = 2) -> PdfFacts:
    import pdfplumber

    try:
        with pdfplumber.open(path) as pdf:
            n_pages = len(pdf.pages)
            text = "\n".join((p.extract_text() or "") for p in pdf.pages[:pages_to_read])
    except Exception as exc:  # noqa: BLE001
        raise UnreadableFileError(f"Cannot open PDF: {exc}") from exc

    facts = PdfFacts(pages=n_pages, has_text=len(text.strip()) > 20, text=text)
    if m := re.search(r"Financial\s+Year\s*:?\s*(\d{4}\s*-\s*\d{2,4})", text, re.I):
        facts.financial_year = _normalise_fy(m.group(1))
    if m := re.search(rf"GSTIN[^\n]*?\b({_GSTIN_ANY})\b", text):
        facts.gstin = m.group(1)
    elif m := re.search(rf"\b({_GSTIN_ANY})\b", text):
        facts.gstin = m.group(1)
    if m := re.search(r"Legal\s+name(?:\s+of\s+the\s+registered\s+person)?\s*[:\-]?\s*([^\n]+)",
                      text, re.I):
        name = m.group(1).strip()
        facts.legal_name = name or None
    if m := re.search(r"\bARN\s*[:\-]?\s*([A-Z]{2}\d{13})\b", text):
        facts.arn = m.group(1)
    return facts
