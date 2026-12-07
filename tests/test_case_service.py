import pytest

from gst_sahayak.core.exceptions import CaseNotFoundError, FolderError
from gst_sahayak.domain.case import NewCase
from gst_sahayak.domain.enums import CaseStatus, CaseType
from gst_sahayak.services.case_service import CaseService
from tests.conftest import VALID_GSTIN


def _data(**over):
    base = dict(case_type=CaseType.SCRUTINY, gstin=VALID_GSTIN, legal_name="Test Traders Pvt Ltd",
                financial_year="2022-23", officer_name="Officer A")
    return NewCase(**{**base, **over})


def test_create_case_assigns_reference_and_audit_event(session):
    svc = CaseService(session)
    case = svc.create_case(_data())
    assert case.case_ref == f"SCR-202223-{case.id:04d}"
    assert case.status is CaseStatus.CREATED
    assert [e.event_type for e in svc.audit_trail(case.case_ref)] == ["CASE_CREATED"]


def test_attach_folder_updates_status_and_audit(session, docs_folder):
    svc = CaseService(session)
    case = svc.create_case(_data())
    inv = svc.attach_folder(case.case_ref, docs_folder)
    assert len(inv.supported) == 8 and inv.ignored == []
    assert case.status is CaseStatus.FOLDER_ATTACHED
    assert svc.audit_trail(case.case_ref)[-1].event_type == "FOLDER_ATTACHED"


def test_attach_missing_folder_fails_without_state_change(session, tmp_path):
    svc = CaseService(session)
    case = svc.create_case(_data())
    with pytest.raises(FolderError):
        svc.attach_folder(case.case_ref, tmp_path / "nope")
    assert case.status is CaseStatus.CREATED


def test_empty_folder_rejected(session, tmp_path):
    (tmp_path / "empty").mkdir()
    svc = CaseService(session)
    case = svc.create_case(_data())
    with pytest.raises(FolderError):
        svc.attach_folder(case.case_ref, tmp_path / "empty")


def test_unknown_case_reference(session):
    with pytest.raises(CaseNotFoundError):
        CaseService(session).get_case("SCR-000000-9999")


def test_new_case_rejects_bad_gstin():
    with pytest.raises(ValueError):
        _data(gstin="27AAPFU0939F1ZX")
