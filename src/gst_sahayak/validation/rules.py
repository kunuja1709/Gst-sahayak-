"""Content checks on normalised tables and on taxpayer identity facts."""

from collections import Counter
from decimal import Decimal
from difflib import SequenceMatcher

import pandas as pd

from gst_sahayak.domain.document_specs import SheetSpec
from gst_sahayak.domain.enums import Kind, Severity
from gst_sahayak.domain.validators import _VALID_STATE_CODES as _STATE_CODES
from gst_sahayak.domain.validators import gstin_checksum_ok, is_valid_gstin_format
from gst_sahayak.extraction.tables import ParseStats
from gst_sahayak.validation.issues import CaseContext, Issue

_TOTAL_TOLERANCE = Decimal("1.00")


def _gstin_problem(value: str) -> str:
    v = value.strip().upper()
    if len(v) != 15:
        return "wrong length"
    if not v.isalnum():
        return "contains symbols or spaces"
    if v[:2] not in _STATE_CODES:
        return "unknown state code"
    return "pattern mismatch"


def _fmt_rows(rows: list[int], limit: int = 5) -> str:
    shown = ", ".join(str(r) for r in rows[:limit])
    return shown + (" ..." if len(rows) > limit else "")


def check_identity(facts_gstin: str | None, facts_fy: str | None, facts_name: str | None,
                   ctx: CaseContext, label: str) -> list[Issue]:
    issues: list[Issue] = []
    if facts_gstin and facts_gstin.upper() != ctx.gstin:
        issues.append(Issue(Severity.ERROR, "TAXPAYER_GSTIN_MISMATCH",
                            f"{label} is for GSTIN {facts_gstin}, but the case GSTIN is {ctx.gstin}."))
    if facts_fy and facts_fy != ctx.financial_year:
        issues.append(Issue(Severity.ERROR, "FY_MISMATCH",
                            f"{label} is for FY {facts_fy}, but the case is for FY {ctx.financial_year}."))
    if facts_name:
        a, b = " ".join(facts_name.upper().split()), " ".join(ctx.legal_name.upper().split())
        if not (a.startswith(b) or b.startswith(a)) and SequenceMatcher(None, a, b).ratio() < 0.6:
            issues.append(Issue(Severity.WARNING, "TAXPAYER_NAME_MISMATCH",
                                f"Legal name in {label} ('{facts_name}') differs from the case "
                                f"('{ctx.legal_name}')."))
    if not (facts_gstin or facts_fy):
        issues.append(Issue(Severity.INFO, "IDENTITY_NOT_VERIFIABLE",
                            f"{label} carries no GSTIN/FY header, so taxpayer identity could not be checked."))
    return issues


def validate_table(df: pd.DataFrame, spec: SheetSpec, stats: ParseStats, ctx: CaseContext,
                   label: str, required_doc: bool) -> list[Issue]:
    issues: list[Issue] = []
    n = len(df)
    kinds = {c.name: c.kind for c in spec.columns}

    if n == 0:
        if spec.empty_ok:
            issues.append(Issue(Severity.WARNING, "EMPTY_REGISTER",
                                f"{label} has no data rows. Treated as a nil register - confirm "
                                "with the taxpayer that there were no such transactions."))
        else:
            sev = Severity.ERROR if required_doc else Severity.WARNING
            issues.append(Issue(sev, "NO_DATA_ROWS", f"{label} has no data rows."))
        return issues

    # numbers/dates that could not be read
    for column, count in stats.unparsable_counts.items():
        kind = kinds.get(column)
        what = "dates" if kind in (Kind.DATE, Kind.PERIOD) else "numbers"
        share = count / max(n, 1)
        sev = Severity.ERROR if share > 0.05 else Severity.WARNING
        issues.append(Issue(sev, "UNREADABLE_VALUES",
                            f"{label}: {count} unreadable {what} in '{column}' "
                            f"({share:.0%} of rows).", f"rows {_fmt_rows(stats.unparsable[column])}"))

    # GSTIN columns
    for column, kind in kinds.items():
        if kind is not Kind.GSTIN or column not in df:
            continue
        present = df[df[column].notna()]
        if present.empty:
            continue
        bad_fmt = present[~present[column].map(is_valid_gstin_format)]
        if len(bad_fmt):
            share = len(bad_fmt) / len(present)
            sev = Severity.ERROR if share > 0.5 else Severity.WARNING
            reasons = Counter(bad_fmt[column].map(_gstin_problem))
            breakdown = ", ".join(f"{why}: {n}" for why, n in reasons.most_common())
            issues.append(Issue(sev, "GSTIN_INVALID_FORMAT",
                                f"{label}: {len(bad_fmt)} of {len(present)} GSTINs in '{column}' "
                                f"are not in valid GSTIN format ({breakdown})"
                                + (" - this column may be mapped wrongly." if sev is Severity.ERROR else "."),
                                f"rows {_fmt_rows(bad_fmt['_row'].tolist())}"))
        good_fmt = present[present[column].map(is_valid_gstin_format)]
        bad_sum = good_fmt[~good_fmt[column].map(gstin_checksum_ok)]
        if len(bad_sum):
            issues.append(Issue(Severity.WARNING, "GSTIN_CHECKSUM",
                                f"{label}: {len(bad_sum)} GSTIN(s) in '{column}' fail the check-digit test "
                                "(possible typing errors).", f"rows {_fmt_rows(bad_sum['_row'].tolist())}"))

    # dates outside the financial year
    if spec.date_fy_severity and "doc_date" in df:
        dates = df[df["doc_date"].notna()]
        outside = dates[(dates["doc_date"] < ctx.fy_start) | (dates["doc_date"] > ctx.fy_end)]
        if len(outside):
            issues.append(Issue(spec.date_fy_severity, "DATE_OUTSIDE_FY",
                                f"{label}: {len(outside)} entries are dated outside FY "
                                f"{ctx.financial_year} (earliest {min(outside['doc_date'])}, "
                                f"latest {max(outside['doc_date'])}).",
                                f"rows {_fmt_rows(outside['_row'].tolist())}"))

    # row totals
    parts = [c for c in ("taxable_value", "igst", "cgst", "sgst", "cess") if c in df]
    if "total" in df and "taxable_value" in df and len(parts) >= 3:
        def off(row) -> bool:
            if row["total"] is None or row["taxable_value"] is None:
                return False
            calc = sum((row[c] for c in parts if row[c] is not None), Decimal(0))
            return abs(row["total"] - calc) > _TOTAL_TOLERANCE
        mismatched = df[df.apply(off, axis=1)]
        if len(mismatched):
            issues.append(Issue(Severity.WARNING, "TOTAL_MISMATCH",
                                f"{label}: {len(mismatched)} rows where TOTAL differs from taxable "
                                "value + taxes by more than Rs 1.",
                                f"rows {_fmt_rows(mismatched['_row'].tolist())}"))

    # Exact repeats are suspicious; the same invoice number with different amounts is normal
    # (one row per tax rate in GSTR-2B, one row per GL line in ERP exports).
    keys = [k for k in spec.duplicate_keys if k in df]
    if keys and len(keys) == len(spec.duplicate_keys):
        amounts = [c for c in ("rate", "taxable_value", "igst", "cgst", "sgst", "cess") if c in df]
        keyed = df.dropna(subset=keys)
        exact = Counter(map(tuple, keyed[keys + amounts].values.tolist()))
        exact_rows = sum(c for c in exact.values() if c > 1)
        by_key = Counter(map(tuple, keyed[keys].values.tolist()))
        multi_rows = sum(c for c in by_key.values() if c > 1) - exact_rows
        if exact_rows:
            issues.append(Issue(Severity.WARNING, "EXACT_DUPLICATE_ROWS",
                                f"{label}: {exact_rows} rows repeat another row exactly (same "
                                f"{' + '.join(keys)} and amounts) - possible duplicate entries."))
        if multi_rows > 0:
            issues.append(Issue(Severity.INFO, "MULTI_LINE_DOCUMENTS",
                                f"{label}: {multi_rows} rows belong to documents that appear on more "
                                "than one row with different amounts (normal for multi-rate or "
                                "multi-line invoices)."))
    return issues


def validate_periods(df: pd.DataFrame, ctx: CaseContext, label: str) -> list[Issue]:
    issues: list[Issue] = []
    if df.empty:
        return [Issue(Severity.ERROR, "NO_DATA_ROWS", f"{label} has no monthly rows.")]
    periods = {p for p in df["period"] if p is not None}
    in_fy = {p for p in periods if ctx.fy_start <= p <= ctx.fy_end}
    if len(in_fy) < 12:
        issues.append(Issue(Severity.WARNING, "PERIODS_INCOMPLETE",
                            f"{label} covers {len(in_fy)} of 12 months of FY {ctx.financial_year}."))
    if periods - in_fy:
        issues.append(Issue(Severity.WARNING, "PERIODS_OUTSIDE_FY",
                            f"{label} has {len(periods - in_fy)} month(s) outside FY {ctx.financial_year}."))
    return issues
