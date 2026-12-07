"""Identify one file by its content, validate it, and extract its data.

Files are recognised by what is *inside* them (sheet names, column headers,
form titles) - never by file name - so a mislabelled upload is still caught.
"""

import math
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from gst_sahayak.core.logging import get_logger
from gst_sahayak.core.parsing import is_blank, normalize_header
from gst_sahayak.domain.document_specs import (
    EXCEL_SPECS,
    PDF_SPECS,
    ExcelDocSpec,
    SheetSpec,
)
from gst_sahayak.domain.enums import DocumentStatus, DocumentType, Severity
from gst_sahayak.extraction.headers import detect_header
from gst_sahayak.extraction.readers import (
    UnreadableFileError,
    read_pdf_facts,
    read_preview,
    read_sheet_rows,
)
from gst_sahayak.extraction.store import ExtractionStore, slug
from gst_sahayak.extraction.tables import ParseStats, extract_metadata, extract_table, extract_wide
from gst_sahayak.validation.issues import (
    CaseContext,
    DocumentResult,
    Issue,
    status_from_issues,
)
from gst_sahayak.validation.rules import check_identity, validate_periods, validate_table

log = get_logger(__name__)
EXCEL_SUFFIXES = {".xlsx", ".xls", ".csv"}


@dataclass
class _Claim:
    sheet_name: str
    doc_spec: ExcelDocSpec
    sheet_spec: SheetSpec
    name_matched: bool
    ratio: float


def _name_matches(sheet_name: str, spec: SheetSpec) -> bool:
    return normalize_header(sheet_name) in {normalize_header(a) for a in spec.name_aliases}


def _collect_claims(preview: dict[str, list[list]]) -> list[_Claim]:
    claims: list[_Claim] = []
    for sheet_name, rows in preview.items():
        for doc_spec in EXCEL_SPECS:
            for sheet_spec in doc_spec.sheets:
                named = _name_matches(sheet_name, sheet_spec)
                if sheet_spec.wide or sheet_spec.passthrough:
                    if named:
                        claims.append(_Claim(sheet_name, doc_spec, sheet_spec, True, 1.0))
                    continue
                header = detect_header(rows, sheet_spec.columns)
                ratio = header.required_ratio if header else 0.0
                accepted = (named and (sheet_spec.name_sufficient or ratio >= 0.5)) or ratio >= 0.8
                if accepted:
                    claims.append(_Claim(sheet_name, doc_spec, sheet_spec, named, ratio))
    return claims


def _arbitrate(claims: list[_Claim]) -> list[_Claim]:
    """Each sheet belongs to at most one document type. Name beats headers; ties are rejected."""
    winners: list[_Claim] = []
    for sheet_name in {c.sheet_name for c in claims}:
        mine = [c for c in claims if c.sheet_name == sheet_name]
        named = [c for c in mine if c.name_matched]
        pool = named or mine
        best = max(c.ratio for c in pool)
        top = [c for c in pool if c.ratio == best]
        if len(top) == 1 or named:
            winners.append(top[0])
    return winners


def _unrecognised(path: Path, issues: list[Issue], status=DocumentStatus.UNRECOGNIZED) -> DocumentResult:
    return DocumentResult(str(path), None, status, issues)


def _validate_excel_document(path: Path, spec: ExcelDocSpec, claims: dict[str, _Claim],
                             ctx: CaseContext, store: ExtractionStore,
                             required_types: set[DocumentType]) -> DocumentResult:
    issues: list[Issue] = []
    extracted: dict[str, str] = {}
    facts: dict = {}
    sheets_used: list[str] = []
    total_rows = 0
    required_doc = spec.doc_type in required_types

    for sheet_spec in spec.sheets:
        claim = claims.get(sheet_spec.key)
        if claim is None:
            if sheet_spec.required:
                issues.append(Issue(Severity.ERROR, "SHEET_MISSING",
                                    f"Required sheet '{sheet_spec.name_aliases[0]}' was not found."))
            continue
        sheets_used.append(claim.sheet_name)
        label = f"{path.name} / {claim.sheet_name}"
        if sheet_spec.passthrough:
            issues.append(Issue(Severity.INFO, "SHEET_NOT_USED_YET",
                                f"Sheet '{claim.sheet_name}' recognised; it is not used in this release."))
            continue
        try:
            rows = read_sheet_rows(path, claim.sheet_name)
        except UnreadableFileError as exc:
            issues.append(Issue(Severity.ERROR, "SHEET_UNREADABLE", str(exc)))
            continue
        csv_name = f"{spec.doc_type.value}__{slug(path.stem)}__{sheet_spec.key}"

        if sheet_spec.wide:
            result = extract_wide(rows)
            if result is None:
                issues.append(Issue(Severity.ERROR, "HEADER_NOT_FOUND",
                                    f"{label}: no 'Tax Period' header row found."))
                continue
            df, stats = result
            if not facts:
                facts = extract_metadata(rows)
                issues += check_identity(facts.get("gstin"), facts.get("financial_year"),
                                         facts.get("legal_name"), ctx, f"{path.name}")
            issues += validate_periods(df, ctx, label)
            for column, count in stats.unparsable_counts.items():
                issues.append(Issue(Severity.WARNING, "UNREADABLE_VALUES",
                                    f"{label}: {count} unreadable numbers in '{column}'."))
            total_rows += len(df)
            extracted[sheet_spec.key] = str(store.save(csv_name, df))
            continue

        is_empty = not any(not is_blank(c) for r in rows for c in r)
        header = None if is_empty else detect_header(rows, sheet_spec.columns)
        if is_empty or (header and not header.missing_required and header.data_start >= len(rows)):
            df, stats = pd.DataFrame(columns=["_row"]), ParseStats()
        elif header is None or header.missing_required:
            missing = [c.aliases[0] for c in sheet_spec.columns
                       if c.required and (header is None or c.name in header.missing_required)]
            issues.append(Issue(Severity.ERROR, "COLUMNS_MISSING",
                                f"{label}: required column(s) not found: {', '.join(missing)}."))
            continue
        else:
            df, stats = extract_table(rows, header, sheet_spec.columns)
            if stats.summary_rows_skipped:
                issues.append(Issue(Severity.INFO, "SUMMARY_ROWS_SKIPPED",
                                    f"{label}: {stats.summary_rows_skipped} total/summary row(s) were skipped."))
        issues += validate_table(df, sheet_spec, stats, ctx, label, required_doc)
        total_rows += len(df)
        extracted[sheet_spec.key] = str(store.save(csv_name, df))

    required_specs = [s for s in spec.sheets if s.required]
    matched_required = sum(1 for s in required_specs if s.key in claims)
    return DocumentResult(
        file_path=str(path), doc_type=spec.doc_type.value, status=status_from_issues(issues),
        issues=issues, sheets=sheets_used, row_count=total_rows,
        confidence=round(matched_required / max(len(required_specs), 1), 2),
        facts=facts, extracted=extracted,
    )


def _process_excel(path: Path, ctx: CaseContext, store: ExtractionStore,
                   required_types: set[DocumentType]) -> list[DocumentResult]:
    try:
        preview = read_preview(path)
    except UnreadableFileError as exc:
        return [_unrecognised(path, [Issue(Severity.ERROR, "FILE_UNREADABLE", str(exc))],
                              DocumentStatus.INVALID)]
    winners = _arbitrate(_collect_claims(preview))
    results: list[DocumentResult] = []
    for spec in EXCEL_SPECS:
        mine = {c.sheet_spec.key: c for c in winners if c.doc_spec is spec}
        required = [s for s in spec.sheets if s.required]
        needed = math.ceil(len(required) / 2)
        if sum(1 for s in required if s.key in mine) >= max(needed, 1):
            results.append(_validate_excel_document(path, spec, mine, ctx, store, required_types))
    if not results:
        sheets = ", ".join(preview) or "none"
        return [_unrecognised(path, [Issue(
            Severity.WARNING, "NOT_RECOGNISED",
            f"{path.name} does not match any expected document (sheets found: {sheets}).")])]
    leftover = [n for n in preview if n not in {s for r in results for s in r.sheets}]
    if leftover:
        results[0].issues.append(Issue(Severity.INFO, "SHEETS_IGNORED",
                                       f"Ignored sheet(s) in {path.name}: {', '.join(leftover)}."))
    return results


def _process_pdf(path: Path, ctx: CaseContext) -> DocumentResult:
    try:
        facts = read_pdf_facts(path)
    except UnreadableFileError as exc:
        return _unrecognised(path, [Issue(Severity.ERROR, "FILE_UNREADABLE", str(exc))],
                             DocumentStatus.INVALID)
    if not facts.has_text:
        return _unrecognised(path, [Issue(
            Severity.ERROR, "PDF_NO_TEXT",
            f"{path.name} has no readable text (scanned image). OCR is not enabled yet - "
            "download the system-generated PDF from the portal instead.")], DocumentStatus.INVALID)
    spec = next((s for s in PDF_SPECS if s.form_pattern.search(facts.text)), None)
    if spec is None:
        return _unrecognised(path, [Issue(Severity.WARNING, "NOT_RECOGNISED",
                                          f"{path.name} is not a recognised GSTR form.")])
    issues = check_identity(facts.gstin, facts.financial_year, facts.legal_name, ctx, path.name)
    if facts.financial_year is None:
        issues.append(Issue(Severity.WARNING, "FY_NOT_FOUND", f"Financial year not found in {path.name}."))
    if facts.gstin is None:
        issues.append(Issue(Severity.WARNING, "GSTIN_NOT_FOUND", f"GSTIN not found in {path.name}."))
    return DocumentResult(
        file_path=str(path), doc_type=spec.doc_type.value, status=status_from_issues(issues),
        issues=issues, confidence=1.0,
        facts={"pages": facts.pages, "financial_year": facts.financial_year, "gstin": facts.gstin,
               "legal_name": facts.legal_name, "arn": facts.arn},
    )


def process_file(path: Path, ctx: CaseContext, store: ExtractionStore,
                 required_types: set[DocumentType]) -> list[DocumentResult]:
    if path.stat().st_size == 0:
        return [_unrecognised(path, [Issue(Severity.ERROR, "FILE_EMPTY", f"{path.name} is empty.")],
                              DocumentStatus.INVALID)]
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return [_process_pdf(path, ctx)]
    if suffix in EXCEL_SUFFIXES:
        return _process_excel(path, ctx, store, required_types)
    return [_unrecognised(path, [Issue(Severity.INFO, "UNSUPPORTED_FORMAT",
                                       f"{path.name}: {suffix} files are not supported yet.")])]
