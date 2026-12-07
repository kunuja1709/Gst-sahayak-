"""Builders for realistic synthetic GST documents (no real taxpayer data)."""

from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from gst_sahayak.domain.validators import gstin_check_char


def make_gstin(state: str = "27", pan: str = "ABCDE1234F", entity: str = "1") -> str:
    body = f"{state}{pan}{entity}Z"
    return body + gstin_check_char(body)


TAXPAYER = make_gstin("27", "AABCI2357N")
SUPPLIER_1 = make_gstin("27", "AAACN1111A")
SUPPLIER_2 = make_gstin("27", "AAACS2222B")
CUSTOMER_1 = make_gstin("27", "AAACL3333C")
MONTHS = ["Apr-22", "May-22", "Jun-22", "Jul-22", "Aug-22", "Sep-22",
          "Oct-22", "Nov-22", "Dec-22", "Jan-23", "Feb-23", "Mar-23"]


def make_pdf(path: Path, lines: list[str]) -> Path:
    c = canvas.Canvas(str(path), pagesize=A4)
    y = 800
    for line in lines:
        c.drawString(40, y, line)
        y -= 18
    c.save()
    return path


def pdf_header(form: str, gstin: str = TAXPAYER, fy: str = "2022-23",
               name: str = "TEST TRADERS PRIVATE LIMITED") -> list[str]:
    return [f"Form {form}", "System generated summary (For reference)", f"Financial year {fy}",
            f"1 GSTIN {gstin}", f"2 (a) Legal name of the registered person {name}"]


def make_gstr2b(path: Path, rows: list[list] | None = None, month_file: bool = False) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "B2B"
    ws.append(["Goods and Services Tax  - GSTR-2B (Quarterly/Monthly)"])
    ws.append([])
    ws.append([])
    ws.append(["Taxable inward supplies received from registered persons"])
    top = ["GSTIN of supplier", "Trade/Legal name", "Invoice Details", None, None, None, "Place of supply",
           "Supply Attract Reverse Charge", "Rate(%)", "Taxable Value (₹)", "Tax Amount", None, None, None,
           "GSTR-1/IFF/GSTR-1A/GSTR-5 Period", "GSTR-1/IFF/GSTR-1A/GSTR-5 Filing Date",
           "ITC Availability", "Reason", "Applicable % of Tax Rate"]
    sub = [None, None, "Invoice number", "Invoice type", "Invoice Date", "Invoice Value(₹)", None, None, None,
           None, "Integrated Tax(₹)", "Central Tax(₹)", "State/UT Tax(₹)", "Cess(₹)", None, None, None, None, None]
    ws.append(top)
    ws.append(sub)
    data = rows if rows is not None else [
        [SUPPLIER_1, "NOVATEK ELECTRO", "S000055/M/2223", "Regular", "11/04/2022", 11800, "Maharashtra", "No",
         18, 10000, 0, 900, 900, 0, "Apr'22", "11/05/2022", "Yes", None, "100%"],
        [SUPPLIER_2, "SHRI ENTERPRISES", "SE-22-1044", "Regular", "28/11/2022", 5900, "Maharashtra", "No",
         18, 5000, 0, 450, 450, 0, "Nov'22", "08/12/2022", "Yes", None, "100%"],
    ]
    for r in data:
        ws.append(r)
    cd = wb.create_sheet("B2B-CDNR")
    cd.append(["Goods and Services Tax  - GSTR-2B (Quarterly/Monthly)"])
    cd.append([])
    cd.append([])
    cd.append(["Debit/Credit notes (Original)"])
    cd.append(["GSTIN of supplier", "Trade/Legal name", "Credit note/Debit note details", None, None, None, None,
               "Place of supply", "Supply Attract Reverse Charge", "Rate(%)", "Taxable Value (₹)",
               "Tax Amount", None, None, None])
    cd.append([None, None, "Note number", "Note type", "Note Supply type", "Note date", "Note Value (₹)",
               None, None, None, None, "Integrated Tax(₹)", "Central Tax(₹)", "State/UT Tax(₹)", "Cess(₹)"])
    cd.append([SUPPLIER_1, "NOVATEK ELECTRO", "CN-1", "Credit note", "Regular", "05/06/2022", 1180,
               "Maharashtra", "No", 18, 1000, 0, 90, 90, 0])
    im = wb.create_sheet("IMPG")
    im.append(["Goods and Services Tax  - GSTR-2B (Quarterly/Monthly)"])
    im.append([])
    im.append([])
    im.append(["Import of goods from overseas on bill of entry"])
    im.append(["Icegate Reference Date", "Port Code", "Bill of Entry Details", None, None, "Amount of tax (₹)"])
    wb.save(path)
    return path


def make_comparison(path: Path, gstin: str = TAXPAYER, name: str = "TEST TRADERS PRIVATE LIMITED",
                    fy: str = "2022-23", months: list[str] | None = None) -> Path:
    months = months or MONTHS
    wb = Workbook()
    first = True
    names = ["Tax Liability Summary", "Comparison Summary", "Tax liability", "Reverse charge",
             "Export and SEZ", "ITC (Other than IMPG)", "ITC (IMPG)", "RCM_LIABILITY_ITC"]
    for sheet in names:
        ws = wb.active if first else wb.create_sheet()
        first = False
        ws.title = sheet
        ws.append(["Goods and Services Tax  - Tax liabilities and ITC comparison"])
        ws.append([])
        ws.append([])
        ws.append([f"GSTIN:   {gstin}", f"Legal name:   {name}", "Report generated at:   20/04/2023 11:55"])
        ws.append([f"Trade name:   {name}", f"Financial Year:   {fy}"])
        ws.append([sheet])
        ws.append(["Tax Period", "Liability as per GSTR-1", None, "Liability as per GSTR-3B", None])
        ws.append([None, "IGST", "CGST", "IGST", "CGST"])
        for m in months:
            ws.append([m, 100, 50, 90, 45])
        ws.append(["Total", 1200, 600, 1080, 540])
    wb.save(path)
    return path


def make_register_format(path: Path, include_rcm_rows: bool = False) -> Path:
    wb = Workbook()
    itc = wb.active
    itc.title = "ITC REGISTER"
    itc.append([])
    itc.append([])
    itc.append(["Sr.No.", "GSTIN of supplier", "Supplier Name", "Invoice No.", "Invoice Date",
                "17 (5) Ineligibal ITC", "Invoice Type", "Specific name of commodity", "Tax Rate",
                "Taxable value", "IGST", "CGST", "SGST", "CESS", "TOTAL", "3B Claim in month", "GSTR 2A Month"])
    itc.append([1, SUPPLIER_1, "NOVATEK ELECTRO", "S000055/M/2223", datetime(2022, 4, 11), "No", "Regular",
                "Cable", 18, 10000, 0, 900, 900, 0, 11800, "Apr-22", "Apr-22"])
    itc.append([2, SUPPLIER_2, "SHRI ENTERPRISES", "SE-22-1044", datetime(2022, 11, 28), "Yes", "Regular",
                "Food", 5, 5000, 0, 125, 125, 0, 5250, "Nov-22", "Nov-22"])
    sup = wb.create_sheet("SUPPLY DETAILS")
    sup.append([])
    sup.append(["Sr.No.", "GSTIN of recipient", "Recipient Name", "Invoice No.", "Invoice Date",
                "Specific name of commodity", "HSN/SAC Code", "Tax Rate", "Taxable value", "IGST", "CGST",
                "SGST", "CESS", "TOTAL", "Shown in GSTR-1"])
    sup.append([1, CUSTOMER_1, "LE-STYLE", "INV-1", datetime(2022, 5, 17), "LED TV", "8528", 18, 20000, 0,
                1800, 1800, 0, 23600, "Yes"])
    rcm = wb.create_sheet("RCM")
    if include_rcm_rows:
        rcm.append(["Sr.No.", "Supplier Name", "Invoice No.", "Invoice Date", "Taxable value", "IGST", "CGST",
                    "SGST", "TOTAL"])
        rcm.append([1, "ABC TRANSPORT", "GTA-1", datetime(2022, 6, 3), 1000, 0, 25, 25, 1050])
    cn = wb.create_sheet("CREDIT NOTE")
    cn.append([])
    cn.append(["AS PER ITC REGISTER"])
    cn.append(["Sr.No.", "GSTIN of recipient", "Recipient Name", "credit note No.", "Credit note Date",
               "Tax Rate", "Taxable value", "IGST", "CGST", "SGST", "CESS", "TOTAL", "Shown in GSTR-1"])
    cn.append([1, CUSTOMER_1, "LE-STYLE", "CN-9", datetime(2022, 7, 1), 18, 1000, 0, 90, 90, 0, 1180, "Yes"])
    rev = wb.create_sheet("ITC REVERSAL")
    rev.append(["Sr.No.", "GSTIN of supplier", "Supplier Name", "Invoice No.", "Invoice Date", "Tax Rate",
                "Taxable value", "IGST", "CGST", "SGST", "CESS", "TOTAL", "Claimed in month",
                "Reversed in month", "Weather interest paid"])
    rev.append([1])
    exp = wb.create_sheet("EXPORT")
    exp.append([])
    exp.append(["Sr.No.", "GSTIN of recipient", "Recipient Name", "Invoice No.", "Invoice Date",
                "Specific name of commodity", "Tax Rate", "Taxable value", "IGST", "CGST", "SGST", "CESS",
                "TOTAL", "Shown in GSTR-1"])
    wb.save(path)
    return path


def make_sales_conso(path: Path, extra_rows: list[list] | None = None) -> Path:
    wb = Workbook()
    p = wb.active
    p.title = "Sheet1"
    p.append([])
    p.append([])
    p.append(["Row Labels", "Sum of LC tax base amount", "Sum of CGST Payable"])
    p.append(["HO", 100, 9])
    p.append(["Grand Total", 100, 9])
    ws = wb.create_sheet("Sales Conso")
    ws.append([])
    ws.append([1, 2, 3])
    ws.append(["Source", "Pstng Date", "Alt Refer Number", "PW&C Bifurcation", "Vendor/Customer Name",
               "Customer GSTIN No", "LC tax base amount", "CGST Payable", "SGST Payable", "IGST Payable",
               "CessAmount", "GST RATE", "HSN/SAC Code", "G/L Description"])
    ws.append(["HO", datetime(2022, 6, 30), "DG2022000001", "B2B", "LE-STYLE", CUSTOMER_1, 1000, 90, 90, 0, 0,
               18, "9972", "Rent"])
    ws.append(["Hotel", datetime(2022, 7, 2), "DG2022000002", "B2C", "Walk-in", None, 500, 45, 45, 0, 0, 18,
               "9963", "Room"])
    for r in extra_rows or []:
        ws.append(r)
    wb.save(path)
    return path


def build_case_folder(folder: Path) -> Path:
    """A complete, valid scrutiny folder."""
    folder.mkdir(parents=True, exist_ok=True)
    make_gstr2b(folder / "2B consolidated.xlsx")
    make_comparison(folder / "comparison statement.xlsx")
    make_register_format(folder / "REGISTER FORMAT.xlsx")
    make_sales_conso(folder / "Sales Register.xlsx")
    make_pdf(folder / "GSTR-1.pdf", pdf_header("GSTR-1/IFF"))
    make_pdf(folder / "GSTR3B.pdf", pdf_header("GSTR-3B"))
    make_pdf(folder / "GSTR9.pdf", pdf_header("GSTR-9"))
    make_pdf(folder / "GSTR-9C.pdf", pdf_header("GSTR-9C"))
    return folder


FY_START, FY_END = date(2022, 4, 1), date(2023, 3, 31)
