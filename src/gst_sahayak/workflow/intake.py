"""Orchestrates the intake workflow: open case -> show checklist -> attach folder.

The CLI calls this class and never talks to services/DB directly, so a future
UI (web or desktop) can reuse the same workflow unchanged.
"""

from pathlib import Path

from sqlalchemy.orm import Session

from gst_sahayak.core.config import Settings
from gst_sahayak.db.models import Case
from gst_sahayak.domain.case import NewCase
from gst_sahayak.domain.checklist import DocumentRequirement, get_case_spec
from gst_sahayak.services.case_service import CaseService
from gst_sahayak.services.document_service import DocumentService, IngestionReport
from gst_sahayak.services.folder_inventory import FolderInventory


class IntakeWorkflow:
    def __init__(self, session: Session, settings: Settings) -> None:
        self.cases = CaseService(session, settings.max_folder_files)
        self.documents = DocumentService(session, settings)

    def open_case(self, data: NewCase) -> tuple[Case, tuple[DocumentRequirement, ...]]:
        case = self.cases.create_case(data)
        return case, get_case_spec(data.case_type).requirements

    def submit_folder(self, case_ref: str, folder: Path) -> FolderInventory:
        return self.cases.attach_folder(case_ref, folder)

    def validate_documents(self, case_ref: str) -> IngestionReport:
        return self.documents.validate_case(case_ref)
