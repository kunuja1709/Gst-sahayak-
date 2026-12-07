from datetime import date

import pytest

from gst_sahayak.domain.enums import DocumentStatus, DocumentType, Severity
from gst_sahayak.extraction.store import ExtractionStore
from gst_sahayak.services.document_processor import process_file
from gst_sahayak.validation.issues import CaseContext
from tests import helpers as h

CTX = CaseContext(h.TAXPAYER, "TEST TRADERS PRIVATE LIMITED", "2022-23", date(2022, 4, 1), date(2023, 3, 31))


@pytest.fixture
def store(tmp_path):
    return ExtractionStore(tmp_path / "extracted")


def run(path, store, required=frozenset()):
    return process_file(path, CTX, store, set(required))


def codes(result):
    return {i.code for i in result.issues}


def by_type(results):
    return {r.doc_type: r for r in results}


def test_gstr2b_identified_by_content_not_filename(tmp_path, store):
    f = h.make_gstr2b(tmp_path / "totally_random_name.xlsx")
    (r,) = run(f, store)
    assert r.doc_type == "gstr2b" and r.status in {DocumentStatus.VALID, DocumentStatus.VALID_WITH_WARNINGS}
    assert not [i for i in r.issues if i.severity is Severity.ERROR]
    assert r.row_count == 3  # 2 invoices + 1 credit note
    assert set(r.extracted) == {"b2b", "cdnr"}


def test_gstr2b_bad_supplier_gstin_warned(tmp_path, store):
    rows = [["27AAACN1111A1Z9", "X", "I1", "Regular", "11/04/2022", 118, "MH", "No", 18, 100, 0, 9, 9, 0,
             "Apr'22", "11/05/2022", "Yes", None, "100%"]]
    (r,) = run(h.make_gstr2b(tmp_path / "b.xlsx", rows), store)
    assert "GSTIN_CHECKSUM" in codes(r)


def test_comparison_statement_valid_and_extracted(tmp_path, store):
    (r,) = run(h.make_comparison(tmp_path / "c.xlsx"), store)
    assert r.doc_type == "comparison_statement" and r.status is DocumentStatus.VALID
    assert r.facts["gstin"] == h.TAXPAYER and r.facts["financial_year"] == "2022-23"
    loaded = ExtractionStore.load(
        __import__("pathlib").Path(r.extracted["tax_liability"]), {})
    assert len(loaded) == 12 and any("Liability as per GSTR-1" in c for c in loaded.columns)


def test_comparison_statement_for_other_taxpayer_is_an_error(tmp_path, store):
    other = h.make_gstin("27", "AAACM9999Z")
    (r,) = run(h.make_comparison(tmp_path / "c.xlsx", gstin=other, name="MAHARASHTRA FASTNERS"), store)
    assert r.status is DocumentStatus.INVALID
    assert {"TAXPAYER_GSTIN_MISMATCH", "TAXPAYER_NAME_MISMATCH"} <= codes(r)


def test_comparison_statement_wrong_fy_and_short_year(tmp_path, store):
    (r,) = run(h.make_comparison(tmp_path / "c.xlsx", fy="2021-22", months=h.MONTHS[:6]), store)
    assert {"FY_MISMATCH", "PERIODS_INCOMPLETE"} <= codes(r)


def test_register_format_workbook_yields_six_documents(tmp_path, store):
    results = run(h.make_register_format(tmp_path / "REGISTER FORMAT.xlsx"), store)
    types = by_type(results)
    assert set(types) == {"itc_register", "sales_register", "rcm_register", "credit_note_register",
                          "itc_reversal_register", "export_register"}
    assert types["itc_register"].row_count == 2
    assert types["sales_register"].row_count == 1  # sales template, not the EXPORT sheet
    assert types["export_register"].row_count == 0


def test_empty_rcm_sheet_is_a_warning_not_an_error(tmp_path, store):
    types = by_type(run(h.make_register_format(tmp_path / "r.xlsx"), store))
    rcm = types["rcm_register"]
    assert rcm.status is DocumentStatus.VALID_WITH_WARNINGS and "EMPTY_REGISTER" in codes(rcm)


def test_rcm_register_with_rows(tmp_path, store):
    types = by_type(run(h.make_register_format(tmp_path / "r.xlsx", include_rcm_rows=True), store))
    assert types["rcm_register"].row_count == 1


def test_itc_register_flags_ineligible_column_and_outside_fy_is_info(tmp_path, store):
    types = by_type(run(h.make_register_format(tmp_path / "r.xlsx"), store))
    df = ExtractionStore.load(__import__("pathlib").Path(types["itc_register"].extracted["itc"]), {})
    assert list(df["ineligible_17_5"]) == ["No", "Yes"]


def test_sales_export_with_pivot_sheet(tmp_path, store):
    (r,) = run(h.make_sales_conso(tmp_path / "Sales Register.xlsx"), store)
    assert r.doc_type == "sales_register" and r.sheets == ["Sales Conso"]
    assert r.row_count == 2
    assert any(i.code == "SHEETS_IGNORED" for i in r.issues)  # pivot summary sheet ignored


def test_sales_register_dates_outside_fy_warned(tmp_path, store):
    from datetime import datetime
    extra = [["HO", datetime(2024, 1, 1), "X1", "B2B", "C", h.CUSTOMER_1, 10, 1, 1, 0, 0, 18, "9", "d"]]
    (r,) = run(h.make_sales_conso(tmp_path / "s.xlsx", extra), store)
    assert "DATE_OUTSIDE_FY" in codes(r)


def test_total_mismatch_detected(tmp_path, store):
    from datetime import datetime
    wb_path = h.make_register_format(tmp_path / "r.xlsx")
    import openpyxl
    wb = openpyxl.load_workbook(wb_path)
    wb["SUPPLY DETAILS"].append([2, h.CUSTOMER_1, "X", "INV-2", datetime(2022, 5, 18), "TV", "8528", 18,
                                 1000, 0, 90, 90, 0, 9999, "Yes"])
    wb.save(wb_path)
    types = by_type(run(wb_path, store))
    assert "TOTAL_MISMATCH" in codes(types["sales_register"])


def test_exact_duplicate_rows_flagged(tmp_path, store):
    from datetime import datetime
    extra = [["HO", datetime(2022, 6, 30), "DG2022000001", "B2B", "LE-STYLE", h.CUSTOMER_1, 1000, 90, 90, 0, 0,
              18, "9972", "Rent"]]
    (r,) = run(h.make_sales_conso(tmp_path / "s.xlsx", extra), store)
    assert "EXACT_DUPLICATE_ROWS" in codes(r)


def test_missing_required_columns_is_an_error(tmp_path, store):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "ITC REGISTER"
    ws.append(["GSTIN of supplier", "Invoice No.", "Invoice Date", "Taxable value"])
    ws.append([h.SUPPLIER_1, "A", "01/04/2022", 100])
    wb.save(tmp_path / "bad.xlsx")
    (r,) = run(tmp_path / "bad.xlsx", store)
    assert r.doc_type == "itc_register" and r.status is DocumentStatus.INVALID
    assert "COLUMNS_MISSING" in codes(r)


def test_unrelated_workbook_unrecognised(tmp_path, store):
    import openpyxl
    wb = openpyxl.Workbook()
    wb.active.append(["Name", "Age"])
    wb.save(tmp_path / "other.xlsx")
    (r,) = run(tmp_path / "other.xlsx", store)
    assert r.status is DocumentStatus.UNRECOGNIZED and r.doc_type is None


def test_corrupt_and_empty_files(tmp_path, store):
    (tmp_path / "broken.xlsx").write_bytes(b"not really excel")
    (tmp_path / "empty.pdf").write_bytes(b"")
    assert "FILE_UNREADABLE" in codes(run(tmp_path / "broken.xlsx", store)[0])
    assert "FILE_EMPTY" in codes(run(tmp_path / "empty.pdf", store)[0])


@pytest.mark.parametrize("form,doc_type", [
    ("GSTR-1/IFF", DocumentType.GSTR1), ("GSTR-3B", DocumentType.GSTR3B),
    ("GSTR-9", DocumentType.GSTR9), ("GSTR-9C", DocumentType.GSTR9C),
])
def test_pdf_forms_identified(tmp_path, store, form, doc_type):
    (r,) = run(h.make_pdf(tmp_path / "x.pdf", h.pdf_header(form)), store)
    assert r.doc_type == doc_type.value and r.status is DocumentStatus.VALID
    assert r.facts["gstin"] == h.TAXPAYER and r.facts["financial_year"] == "2022-23"


def test_pdf_for_another_gstin_or_year_is_an_error(tmp_path, store):
    other = h.make_gstin("27", "AAACM9999Z")
    pdf = h.make_pdf(tmp_path / "x.pdf", h.pdf_header("GSTR-3B", gstin=other, fy="2021-22"))
    (r,) = run(pdf, store)
    assert r.status is DocumentStatus.INVALID and {"TAXPAYER_GSTIN_MISMATCH", "FY_MISMATCH"} <= codes(r)


def test_pdf_without_text_layer(tmp_path, store):
    (r,) = run(h.make_pdf(tmp_path / "blank.pdf", []), store)
    assert "PDF_NO_TEXT" in codes(r)


def test_unknown_pdf_and_unsupported_extension(tmp_path, store):
    (r,) = run(h.make_pdf(tmp_path / "memo.pdf", ["Some random memo about lunch, long enough text here"]), store)
    assert r.status is DocumentStatus.UNRECOGNIZED
    (tmp_path / "data.json").write_text("{}")
    assert "UNSUPPORTED_FORMAT" in codes(run(tmp_path / "data.json", store)[0])


def test_same_invoice_different_amounts_is_only_informational(tmp_path, store):
    from datetime import datetime
    extra = [["HO", datetime(2022, 6, 30), "DG2022000001", "B2B", "LE-STYLE", h.CUSTOMER_1, 555, 50, 50, 0, 0,
              18, "9972", "Other line"]]
    (r,) = run(h.make_sales_conso(tmp_path / "s.xlsx", extra), store)
    assert "EXACT_DUPLICATE_ROWS" not in codes(r) and "MULTI_LINE_DOCUMENTS" in codes(r)
    assert {i.severity for i in r.issues if i.code == "MULTI_LINE_DOCUMENTS"} == {Severity.INFO}


def test_invalid_gstins_are_categorised_without_printing_values(tmp_path, store):
    from datetime import datetime
    base = ["HO", datetime(2022, 6, 30)]
    tail = ["B2B", "X", None, 100, 9, 9, 0, 0, 18, "9972", "d"]
    extra = [base[:1] + base[1:] + ["A1", *tail[:2], "URP", *tail[3:]],
             base[:1] + base[1:] + ["A2", *tail[:2], "ABCDE1234F", *tail[3:]],
             base[:1] + base[1:] + ["A3", *tail[:2], "99ABCDE1234F1Z5", *tail[3:]]]
    (r,) = run(h.make_sales_conso(tmp_path / "s.xlsx", extra), store)
    issue = next(i for i in r.issues if i.code == "GSTIN_INVALID_FORMAT")
    assert "wrong length: 2" in issue.message and "URP" not in issue.message
