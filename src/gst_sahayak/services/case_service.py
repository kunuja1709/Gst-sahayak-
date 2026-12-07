"""Case lifecycle operations. All writes also produce audit events."""

from pathlib import Path
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from gst_sahayak.core.exceptions import CaseNotFoundError
from gst_sahayak.core.logging import get_logger
from gst_sahayak.db.models import AuditEvent, Case
from gst_sahayak.domain.case import NewCase
from gst_sahayak.domain.checklist import get_case_spec
from gst_sahayak.domain.enums import CaseStatus
from gst_sahayak.services.folder_inventory import FolderInventory, inventory_folder

log = get_logger(__name__)


class CaseService:
    def __init__(self, session: Session, max_folder_files: int = 500) -> None:
        self._s = session
        self._max_files = max_folder_files

    def _audit(self, case: Case, event_type: str, actor: str, **detail) -> None:
        self._s.add(AuditEvent(case_id=case.id, event_type=event_type, actor=actor, detail=detail))

    def create_case(self, data: NewCase) -> Case:
        spec = get_case_spec(data.case_type)  # raises if case type is disabled
        case = Case(
            case_ref=f"PENDING-{uuid4().hex}",
            case_type=data.case_type,
            status=CaseStatus.CREATED,
            gstin=data.gstin,
            legal_name=data.legal_name,
            trade_name=data.trade_name,
            financial_year=data.financial_year,
            officer_name=data.officer_name,
        )
        self._s.add(case)
        self._s.flush()  # assigns case.id
        fy = data.financial_year.replace("-", "")
        case.case_ref = f"{spec.prefix}-{fy}-{case.id:04d}"
        self._audit(case, "CASE_CREATED", data.officer_name,
                    case_type=data.case_type.value, gstin=data.gstin,
                    financial_year=data.financial_year)
        self._s.flush()
        log.info("case_created", case_ref=case.case_ref)
        return case

    def get_case(self, case_ref: str) -> Case:
        case = self._s.scalar(select(Case).where(Case.case_ref == case_ref.strip().upper()))
        if case is None:
            raise CaseNotFoundError(f"No case found with reference '{case_ref}'.")
        return case

    def list_cases(self, limit: int = 50) -> list[Case]:
        return list(self._s.scalars(select(Case).order_by(Case.id.desc()).limit(limit)))

    def attach_folder(self, case_ref: str, folder: Path) -> FolderInventory:
        case = self.get_case(case_ref)
        inventory = inventory_folder(folder, self._max_files)  # raises FolderError
        case.folder_path = str(inventory.folder)
        case.status = CaseStatus.FOLDER_ATTACHED
        self._audit(case, "FOLDER_ATTACHED", case.officer_name,
                    folder=str(inventory.folder),
                    supported_files=len(inventory.supported),
                    ignored_files=len(inventory.ignored))
        self._s.flush()
        log.info("folder_attached", case_ref=case.case_ref, files=len(inventory.supported))
        return inventory

    def audit_trail(self, case_ref: str) -> list[AuditEvent]:
        return list(self.get_case(case_ref).events)
