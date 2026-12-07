from gst_sahayak.domain.document_specs import GSTR2B_SPEC, ITC_REGISTER_SPEC
from gst_sahayak.extraction.headers import detect_header

B2B = GSTR2B_SPEC.sheets[0].columns
ITC = ITC_REGISTER_SPEC.sheets[0].columns


def test_two_row_portal_header():
    rows = [
        ["title"], [], [],
        ["GSTIN of supplier", "Invoice Details", None, None, None, "Taxable Value (₹)", "Tax Amount", None, None, None],
        [None, "Invoice number", "Invoice type", "Invoice Date", "Invoice Value(₹)", None,
         "Integrated Tax(₹)", "Central Tax(₹)", "State/UT Tax(₹)", "Cess(₹)"],
        ["27AAAAA0000A1Z5", "INV1", "Regular", "01/04/2022", 100, 90, 0, 5, 5, 0],
    ]
    h = detect_header(rows, B2B)
    assert h is not None and h.n_header_rows == 2 and h.data_start == 5
    assert h.missing_required == []
    assert h.mapping["supplier_gstin"] == 0 and h.mapping["doc_number"] == 1
    assert h.mapping["igst"] == 6 and h.mapping["sgst"] == 8


def test_single_header_with_typo_alias_and_offset():
    rows = [[], [], ["Sr.No.", "GSTIN of supplier", "Invoice No.", "Invoice Date", "17 (5) Ineligibal ITC",
                     "Taxable value", "IGST", "CGST", "SGST", "3B Claim in month"]]
    h = detect_header(rows, ITC)
    assert h is not None and h.n_header_rows == 1 and h.data_start == 3
    assert "ineligible_17_5" in h.mapping and h.missing_required == []


def test_missing_required_columns_reported():
    rows = [["GSTIN of supplier", "Invoice No.", "Invoice Date", "Taxable value"]]
    h = detect_header(rows, ITC)
    assert h is not None
    assert {"igst", "cgst", "sgst", "claim_month_3b"} <= set(h.missing_required)


def test_unrelated_sheet_has_no_header():
    assert detect_header([["foo", "bar"], [1, 2]], ITC) is None
