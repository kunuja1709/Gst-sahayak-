from pathlib import Path

from sqlalchemy import select

from gst_sahayak.db.models import Document, ValidationIssue
from gst_sahayak.domain.case import NewCase
from gst_sahayak.domain.enums import CaseStatus, CaseType, Severity
from gst_sahayak.services.case_service import CaseService
from gst_sahayak.services.document_service import DocumentService
from tests import helpers as h


def _case(session, folder: Path, **over):
    svc = CaseService(session)
    base = dict(case_type=CaseType.SCRUTINY, gstin=h.TAXPAYER, legal_name="TEST TRADERS PRIVATE LIMITED",
                financial_year="2022-23", officer_name="Officer A")
    case = svc.create_case(NewCase(**{**base, **over}))
    svc.attach_folder(case.case_ref, folder)
    return case


def test_complete_folder_validates_and_persists(session, settings, docs_folder):
    case = _case(session, docs_folder)
    report = DocumentService(session, settings).validate_case(case.case_ref)
    assert not report.blocking and case.status is CaseStatus.DOCUMENTS_VALIDATED
    states = {c.requirement.doc_type.value: c.state for c in report.coverage}
    assert states["gstr2b"] in {"ok", "warnings"} and states["rcm_register"] == "warnings"
    assert states["gstr2a"] == "missing"  # optional, so not blocking
    docs = session.scalars(select(Document).where(Document.case_id == case.id)).all()
    assert {d.doc_type for d in docs} >= {"gstr1", "gstr3b", "gstr9", "gstr9c", "itc_register",
                                          "sales_register", "comparison_statement", "gstr2b"}
    assert all(len(d.sha256) == 64 for d in docs)
    assert report.report_path.exists()
    events = [e.event_type for e in case.events]
    assert events[-1] == "DOCUMENTS_VALIDATED"


def test_missing_required_document_blocks(session, settings, docs_folder):
    (docs_folder / "GSTR3B.pdf").unlink()
    case = _case(session, docs_folder)
    report = DocumentService(session, settings).validate_case(case.case_ref)
    assert report.blocking and case.status is CaseStatus.FOLDER_ATTACHED
    assert any(i.code == "DOCUMENT_MISSING" and i.severity is Severity.ERROR for i in report.case_issues)


def test_wrong_taxpayer_documents_block(session, settings, docs_folder):
    h.make_comparison(docs_folder / "comparison statement.xlsx", gstin=h.make_gstin("27", "AAACM9999Z"),
                      name="OTHER COMPANY LTD")
    case = _case(session, docs_folder)
    report = DocumentService(session, settings).validate_case(case.case_ref)
    assert report.blocking
    assert any(i.code == "TAXPAYER_GSTIN_MISMATCH" for _, i in report.all_issues())


def test_revalidation_replaces_previous_records(session, settings, docs_folder):
    case = _case(session, docs_folder)
    svc = DocumentService(session, settings)
    first = svc.validate_case(case.case_ref)
    (docs_folder / "GSTR3B.pdf").unlink()
    second = svc.validate_case(case.case_ref)
    assert first.blocking is False and second.blocking is True
    docs = session.scalars(select(Document).where(Document.case_id == case.id)).all()
    assert "gstr3b" not in {d.doc_type for d in docs}
    assert len([e for e in case.events if e.event_type == "DOCUMENTS_VALIDATED"]) == 2
    codes = {i.code for i in session.scalars(select(ValidationIssue).where(ValidationIssue.case_id == case.id))}
    assert "DOCUMENT_MISSING" in codes


def test_duplicate_non_multi_document_warned_but_multiple_2b_allowed(session, settings, docs_folder):
    h.make_pdf(docs_folder / "GSTR9_copy.pdf", h.pdf_header("GSTR-9"))
    h.make_gstr2b(docs_folder / "monthly 2B.xlsx")
    case = _case(session, docs_folder)
    report = DocumentService(session, settings).validate_case(case.case_ref)
    codes = {i.code for i in report.case_issues}
    assert "DUPLICATE_DOCUMENT" in codes and "MULTIPLE_FILES" in codes
    assert not report.blocking
