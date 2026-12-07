"""Declarative descriptions of every document the system can recognise.

Identification and validation are driven entirely by these specs, so supporting
a new layout means adding data here, not writing new logic.

ASSUMPTIONS (confirm with GST officers):
  * RCM register layout is not provided in the officer template; the columns
    below follow the template's other registers.
  * Company sales registers are free-form exports (e.g. an ERP "Sales Conso"
    sheet), so many header aliases are accepted.
"""

import re
from dataclasses import dataclass

from gst_sahayak.domain.enums import DocumentType, Kind, Severity


@dataclass(frozen=True)
class ColumnSpec:
    name: str
    aliases: tuple[str, ...]
    kind: Kind = Kind.TEXT
    required: bool = False


@dataclass(frozen=True)
class SheetSpec:
    key: str
    name_aliases: tuple[str, ...]
    columns: tuple[ColumnSpec, ...] = ()
    required: bool = True
    name_sufficient: bool = False  # a matching sheet name alone identifies it
    wide: bool = False  # period-indexed wide table (comparison statement)
    passthrough: bool = False  # recognised but not parsed yet
    empty_ok: bool = False  # an empty sheet is a warning (nil register), not an error
    date_fy_severity: Severity | None = None
    duplicate_keys: tuple[str, ...] = ()
    counterparty_gstin: str | None = None


@dataclass(frozen=True)
class ExcelDocSpec:
    doc_type: DocumentType
    sheets: tuple[SheetSpec, ...]
    allow_multiple: bool = False


@dataclass(frozen=True)
class PdfDocSpec:
    doc_type: DocumentType
    form_pattern: re.Pattern


def _c(name: str, kind: Kind, *aliases: str, required: bool = False) -> ColumnSpec:
    return ColumnSpec(name, aliases, kind, required)


def _tax(required: bool = True) -> tuple[ColumnSpec, ...]:
    return (
        _c("taxable_value", Kind.AMOUNT, "Taxable value", "Taxable Value (₹)", "LC tax base amount",
           "Taxable amount", required=required),
        _c("igst", Kind.AMOUNT, "IGST", "Integrated Tax(₹)", "Integrated Tax", "IGST Payable",
           "IGST Amount", required=required),
        _c("cgst", Kind.AMOUNT, "CGST", "Central Tax(₹)", "Central Tax", "CGST Payable",
           "CGST Amount", required=required),
        _c("sgst", Kind.AMOUNT, "SGST", "SGST/UTGST", "State/UT Tax(₹)", "State/UT Tax",
           "SGST Payable", "UTGST", "SGST Amount", required=required),
        _c("cess", Kind.AMOUNT, "CESS", "Cess(₹)", "CessAmount", "Cess Amount"),
    )


_RATE = _c("rate", Kind.AMOUNT, "Tax Rate", "Rate(%)", "GST RATE", "Rate")
_TOTAL = _c("total", Kind.AMOUNT, "TOTAL", "Total Amount", "Invoice Total")

# ---- GSTR-2B (portal workbook; monthly or 12 months consolidated) -----------
_GSTR2B_COMMON = (
    _c("supplier_name", Kind.TEXT, "Trade/Legal name"),
    _c("place_of_supply", Kind.TEXT, "Place of supply"),
    _c("reverse_charge", Kind.TEXT, "Supply Attract Reverse Charge"),
    _RATE,
    _c("gstr1_period", Kind.PERIOD, "GSTR-1/IFF/GSTR-1A/GSTR-5 Period"),
    _c("gstr1_filing_date", Kind.DATE, "GSTR-1/IFF/GSTR-1A/GSTR-5 Filing Date"),
    _c("itc_availability", Kind.TEXT, "ITC Availability"),
    _c("reason", Kind.TEXT, "Reason"),
    _c("applicable_pct", Kind.TEXT, "Applicable % of Tax Rate"),
    _c("source", Kind.TEXT, "Source"),
    _c("irn", Kind.TEXT, "IRN"),
    _c("irn_date", Kind.DATE, "IRN Date"),
)

GSTR2B_SPEC = ExcelDocSpec(
    DocumentType.GSTR2B,
    sheets=(
        SheetSpec(
            "b2b", ("B2B",),
            columns=(
                _c("supplier_gstin", Kind.GSTIN, "GSTIN of supplier", required=True),
                _c("doc_number", Kind.TEXT, "Invoice number", "Invoice No", required=True),
                _c("doc_type", Kind.TEXT, "Invoice type", required=True),
                _c("doc_date", Kind.DATE, "Invoice Date", required=True),
                _c("doc_value", Kind.AMOUNT, "Invoice Value(₹)", "Invoice Value", required=True),
                *_tax(), *_GSTR2B_COMMON,
            ),
            date_fy_severity=Severity.INFO,
            duplicate_keys=("supplier_gstin", "doc_number", "doc_date"),
            counterparty_gstin="supplier_gstin",
        ),
        SheetSpec(
            "cdnr", ("CDNR", "B2B-CDNR"), required=False,
            columns=(
                _c("supplier_gstin", Kind.GSTIN, "GSTIN of supplier", required=True),
                _c("doc_number", Kind.TEXT, "Note number", required=True),
                _c("doc_type", Kind.TEXT, "Note type", required=True),
                _c("doc_date", Kind.DATE, "Note date", required=True),
                _c("doc_value", Kind.AMOUNT, "Note Value (₹)", "Note Value", required=True),
                _c("note_supply_type", Kind.TEXT, "Note Supply type"),
                *_tax(), *_GSTR2B_COMMON,
            ),
            date_fy_severity=Severity.INFO,
            duplicate_keys=("supplier_gstin", "doc_number", "doc_date"),
            counterparty_gstin="supplier_gstin",
        ),
        SheetSpec("b2ba", ("B2BA",), required=False, name_sufficient=True, passthrough=True),
        SheetSpec("cdnra", ("CDNRA", "B2B-CDNRA"), required=False, name_sufficient=True,
                  passthrough=True),
        SheetSpec("impg", ("IMPG",), required=False, name_sufficient=True, passthrough=True),
    ),
    allow_multiple=True,  # monthly files may sit beside the consolidated workbook
)

# ---- Departmental comparison statement (wide, period-indexed) --------------
COMPARISON_SPEC = ExcelDocSpec(
    DocumentType.COMPARISON_STATEMENT,
    sheets=(
        SheetSpec("tax_liability_summary", ("Tax Liability Summary",), name_sufficient=True, wide=True),
        SheetSpec("comparison_summary", ("Comparison Summary",), name_sufficient=True, wide=True),
        SheetSpec("tax_liability", ("Tax liability",), name_sufficient=True, wide=True),
        SheetSpec("reverse_charge", ("Reverse charge",), name_sufficient=True, wide=True),
        SheetSpec("export_sez", ("Export and SEZ",), required=False, name_sufficient=True, wide=True),
        SheetSpec("itc_other_than_impg", ("ITC (Other than IMPG)",), name_sufficient=True, wide=True),
        SheetSpec("itc_impg", ("ITC (IMPG)",), required=False, name_sufficient=True, wide=True),
        SheetSpec("rcm_liability_itc", ("RCM_LIABILITY_ITC",), name_sufficient=True, wide=True),
    ),
)

# ---- Company registers ------------------------------------------------------
_SALES_COLUMNS = (
    _c("customer_gstin", Kind.GSTIN, "GSTIN of recipient", "Customer GSTIN No", "Customer GSTIN",
       "Recipient GSTIN", required=True),
    _c("customer_name", Kind.TEXT, "Recipient Name", "Vendor/Customer Name", "Customer Name"),
    _c("doc_number", Kind.TEXT, "Invoice No.", "Alt Refer Number", "Invoice Number",
       "Document Number", required=True),
    _c("doc_date", Kind.DATE, "Invoice Date", "Pstng Date", "Posting Date", "Document Date",
       required=True),
    _c("hsn_sac", Kind.TEXT, "HSN/SAC Code", "HSN", "SAC"),
    _c("description", Kind.TEXT, "Specific name of commodity", "G/L Description"),
    _c("category", Kind.TEXT, "PW&C Bifurcation"),
    _c("source_unit", Kind.TEXT, "Source"),
    _c("shown_in_gstr1", Kind.TEXT, "Shown in GSTR-1"),
    _RATE, *_tax(), _TOTAL,
)

SALES_REGISTER_SPEC = ExcelDocSpec(
    DocumentType.SALES_REGISTER,
    sheets=(SheetSpec(
        "sales", ("SUPPLY DETAILS", "Sales Register", "Sales Conso", "Sales", "Supply Details"),
        columns=_SALES_COLUMNS, name_sufficient=True, date_fy_severity=Severity.WARNING,
        duplicate_keys=("customer_gstin", "doc_number", "doc_date"),
        counterparty_gstin="customer_gstin",
    ),),
)

EXPORT_REGISTER_SPEC = ExcelDocSpec(
    DocumentType.EXPORT_REGISTER,
    sheets=(SheetSpec(
        "export", ("EXPORT", "Export Register", "Exports"),
        columns=tuple(c for c in _SALES_COLUMNS if c.name not in {"hsn_sac", "category", "source_unit"}),
        name_sufficient=True, empty_ok=True, date_fy_severity=Severity.WARNING,
        duplicate_keys=("customer_gstin", "doc_number", "doc_date"),
        counterparty_gstin="customer_gstin",
    ),),
)

ITC_REGISTER_SPEC = ExcelDocSpec(
    DocumentType.ITC_REGISTER,
    sheets=(SheetSpec(
        "itc", ("ITC REGISTER", "ITC", "Purchase Register", "Purchase"),
        columns=(
            _c("supplier_gstin", Kind.GSTIN, "GSTIN of supplier", "Supplier GSTIN", "Vendor GSTIN",
               required=True),
            _c("supplier_name", Kind.TEXT, "Supplier Name", "Vendor Name"),
            _c("doc_number", Kind.TEXT, "Invoice No.", "Invoice Number", "Bill No", required=True),
            _c("doc_date", Kind.DATE, "Invoice Date", "Bill Date", required=True),
            _c("ineligible_17_5", Kind.TEXT, "17 (5) Ineligibal ITC", "17(5) Ineligible ITC",
               "Ineligible ITC", "Section 17(5)"),
            _c("invoice_type", Kind.TEXT, "Invoice Type"),
            _c("description", Kind.TEXT, "Specific name of commodity", "Description"),
            _RATE, *_tax(), _TOTAL,
            _c("claim_month_3b", Kind.PERIOD, "3B Claim in month", "GSTR-3B claim month",
               required=True),
            _c("gstr2a_month", Kind.PERIOD, "GSTR 2A Month"),
        ),
        name_sufficient=True, date_fy_severity=Severity.INFO,
        duplicate_keys=("supplier_gstin", "doc_number", "doc_date"),
        counterparty_gstin="supplier_gstin",
    ),),
)

RCM_REGISTER_SPEC = ExcelDocSpec(  # layout ASSUMED - see module docstring
    DocumentType.RCM_REGISTER,
    sheets=(SheetSpec(
        "rcm", ("RCM", "RCM Register", "Reverse Charge"),
        columns=(
            _c("supplier_gstin", Kind.GSTIN, "GSTIN of supplier", "Supplier GSTIN"),
            _c("supplier_name", Kind.TEXT, "Supplier Name", "Vendor Name", required=True),
            _c("doc_number", Kind.TEXT, "Invoice No.", "Invoice Number", "Document No",
               required=True),
            _c("doc_date", Kind.DATE, "Invoice Date", "Document Date", required=True),
            _c("nature_of_supply", Kind.TEXT, "Nature of supply", "Description of supply",
               "Specific name of commodity", "Category"),
            _c("hsn_sac", Kind.TEXT, "HSN/SAC Code", "HSN", "SAC"),
            _RATE, *_tax(), _TOTAL,
            _c("rcm_paid_month", Kind.PERIOD, "RCM paid in month", "Paid in month",
               "3B Payment in month"),
            _c("itc_claim_month", Kind.PERIOD, "ITC claimed in month", "3B Claim in month"),
        ),
        name_sufficient=True, empty_ok=True, date_fy_severity=Severity.WARNING,
        duplicate_keys=("supplier_name", "doc_number", "doc_date"),
    ),),
)

CREDIT_NOTE_SPEC = ExcelDocSpec(
    DocumentType.CREDIT_NOTE_REGISTER,
    sheets=(SheetSpec(
        "credit_note", ("CREDIT NOTE", "Credit Notes", "Credit Note Register"),
        columns=(
            _c("customer_gstin", Kind.GSTIN, "GSTIN of recipient", "Recipient GSTIN", required=True),
            _c("customer_name", Kind.TEXT, "Recipient Name"),
            _c("doc_number", Kind.TEXT, "credit note No.", "Credit Note Number", required=True),
            _c("doc_date", Kind.DATE, "Credit note Date", required=True),
            _c("shown_in_gstr1", Kind.TEXT, "Shown in GSTR-1"),
            _RATE, *_tax(), _TOTAL,
        ),
        name_sufficient=True, empty_ok=True, date_fy_severity=Severity.WARNING,
        duplicate_keys=("customer_gstin", "doc_number", "doc_date"),
        counterparty_gstin="customer_gstin",
    ),),
)

ITC_REVERSAL_SPEC = ExcelDocSpec(
    DocumentType.ITC_REVERSAL_REGISTER,
    sheets=(SheetSpec(
        "itc_reversal", ("ITC REVERSAL", "ITC Reversals", "Reversal"),
        columns=(
            _c("supplier_gstin", Kind.GSTIN, "GSTIN of supplier", required=True),
            _c("supplier_name", Kind.TEXT, "Supplier Name"),
            _c("doc_number", Kind.TEXT, "Invoice No.", required=True),
            _c("doc_date", Kind.DATE, "Invoice Date", required=True),
            _RATE, *_tax(), _TOTAL,
            _c("claimed_month", Kind.PERIOD, "Claimed in month"),
            _c("reversed_month", Kind.PERIOD, "Reversed in month"),
            _c("interest_paid", Kind.TEXT, "Weather interest paid", "Whether interest paid"),
        ),
        name_sufficient=True, empty_ok=True, date_fy_severity=Severity.INFO,
        counterparty_gstin="supplier_gstin",
    ),),
)

EXCEL_SPECS: tuple[ExcelDocSpec, ...] = (
    GSTR2B_SPEC, COMPARISON_SPEC, SALES_REGISTER_SPEC, EXPORT_REGISTER_SPEC,
    ITC_REGISTER_SPEC, RCM_REGISTER_SPEC, CREDIT_NOTE_SPEC, ITC_REVERSAL_SPEC,
)

PDF_SPECS: tuple[PdfDocSpec, ...] = (
    PdfDocSpec(DocumentType.GSTR9C, re.compile(r"Form\s+GSTR-?9C(?![A-Za-z0-9])", re.I)),
    PdfDocSpec(DocumentType.GSTR9, re.compile(r"Form\s+GSTR-?9(?![A-Za-z0-9])", re.I)),
    PdfDocSpec(DocumentType.GSTR3B, re.compile(r"Form\s+GSTR-?3B(?![A-Za-z0-9])", re.I)),
    PdfDocSpec(DocumentType.GSTR1, re.compile(r"Form\s+GSTR-?1(?![A-Za-z0-9])", re.I)),
)
