"""Validate every document in a case folder and reconcile it with the checklist."""

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import delete
from sqlalchemy.orm import Session

from gst_sahayak.core.config import Settings
from gst_sahayak.core.logging import get_logger
from gst_sahayak.core.parsing import fy_bounds
from gst_sahayak.db.models import AuditEvent, Document, ValidationIssue
from gst_sahayak.domain.checklist import DocumentRequirement, get_case_spec
from gst_sahayak.domain.document_specs import EXCEL_SPECS
from gst_sahayak.domain.enums import CaseStatus, DocumentStatus, Necessity, Severity
from gst_sahayak.extraction.store import ExtractionStore
from gst_sahayak.services.case_service import CaseService
from gst_sahayak.services.document_processor import process_file
from gst_sahayak.services.folder_inventory import inventory_folder
from gst_sahayak.validation.issues import CaseContext, DocumentResult, Issue

log = get_logger(__name__)
_MULTI_ALLOWED = {s.doc_type.value for s in EXCEL_SPECS if s.allow_multiple}


@dataclass
class RequirementStatus:
    requirement: DocumentRequirement
    state: str  # ok | warnings | invalid | missing | duplicate
    files: list[str] = field(default_factory=list)


@dataclass
class IngestionReport:
    case_ref: str
    results: list[DocumentResult]
    coverage: list[RequirementStatus]
    case_issues: list[Issue]
    blocking: bool
    report_path: Path

    def all_issues(self) -> list[tuple[str, Issue]]:
        rows = [("Checklist", i) for i in self.case_issues]
        for r in self.results:
            rows += [(Path(r.file_path).name, i) for i in r.issues]
        order = {Severity.ERROR: 0, Severity.WARNING: 1, Severity.INFO: 2}
        return sorted(rows, key=lambda t: order[t[1].severity])


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


class DocumentService:
    def __init__(self, session: Session, settings: Settings) -> None:
        self._s = session
        self._settings = settings
        self._cases = CaseService(session, settings.max_folder_files)

    def validate_case(self, case_ref: str) -> IngestionReport:
        case = self._cases.get_case(case_ref)
        inventory = inventory_folder(Path(case.folder_path or ""), self._settings.max_folder_files)
        spec = get_case_spec(case.case_type)
        start, end = fy_bounds(case.financial_year)
        ctx = CaseContext(case.gstin, case.legal_name, case.financial_year, start, end)
        required = {r.doc_type for r in spec.requirements if r.necessity is Necessity.REQUIRED}
        case_dir = self._settings.cases_dir / case.case_ref
        store = ExtractionStore(case_dir / "extracted")

        results: list[DocumentResult] = []
        for path in inventory.supported:
            results += process_file(path, ctx, store, required)

        coverage, case_issues = self._reconcile(spec.requirements, results)
        for r in results:
            if r.doc_type is None:
                case_issues.append(Issue(Severity.INFO if r.status is DocumentStatus.UNRECOGNIZED
                                         else Severity.ERROR, "FILE_NOT_USED",
                                         f"{Path(r.file_path).name} was not used."))
        blocking = any(i.severity is Severity.ERROR for i in case_issues) or any(
            i.severity is Severity.ERROR for r in results if r.doc_type for i in r.issues)

        self._persist(case, results, case_issues)
        case.status = CaseStatus.FOLDER_ATTACHED if blocking else CaseStatus.DOCUMENTS_VALIDATED
        report_path = self._write_report(case_dir, case.case_ref, results, coverage, case_issues, blocking)
        self._s.add(AuditEvent(
            case_id=case.id, event_type="DOCUMENTS_VALIDATED", actor=case.officer_name,
            detail={"documents": len([r for r in results if r.doc_type]),
                    "errors": sum(i.severity is Severity.ERROR for _, i in
                                  IngestionReport(case.case_ref, results, coverage, case_issues,
                                                  blocking, report_path).all_issues()),
                    "blocking": blocking, "report": str(report_path)}))
        self._s.flush()
        log.info("documents_validated", case_ref=case.case_ref, blocking=blocking)
        return IngestionReport(case.case_ref, results, coverage, case_issues, blocking, report_path)

    @staticmethod
    def _reconcile(requirements, results) -> tuple[list[RequirementStatus], list[Issue]]:
        coverage: list[RequirementStatus] = []
        issues: list[Issue] = []
        for req in requirements:
            found = [r for r in results if r.doc_type == req.doc_type.value]
            names = sorted({Path(r.file_path).name for r in found})
            if not found:
                sev = {Necessity.REQUIRED: Severity.ERROR, Necessity.IF_APPLICABLE: Severity.WARNING,
                       Necessity.OPTIONAL: Severity.INFO}[req.necessity]
                issues.append(Issue(sev, "DOCUMENT_MISSING",
                                    f"{req.title}: not found in the folder ({req.necessity.value.lower()})."))
                coverage.append(RequirementStatus(req, "missing"))
                continue
            state = "ok"
            if any(r.status is DocumentStatus.INVALID for r in found):
                state = "invalid"
            elif any(r.status is DocumentStatus.VALID_WITH_WARNINGS for r in found):
                state = "warnings"
            if len(found) > 1 and req.doc_type.value not in _MULTI_ALLOWED:
                issues.append(Issue(Severity.WARNING, "DUPLICATE_DOCUMENT",
                                    f"{req.title}: {len(found)} files matched ({', '.join(names)}). "
                                    "Keep only the correct one."))
                state = "duplicate" if state == "ok" else state
            elif len(found) > 1:
                issues.append(Issue(Severity.INFO, "MULTIPLE_FILES",
                                    f"{req.title}: {len(found)} files found; overlapping entries will "
                                    "be de-duplicated during reconciliation."))
            coverage.append(RequirementStatus(req, state, names))
        return coverage, issues

    def _persist(self, case, results, case_issues) -> None:
        self._s.execute(delete(ValidationIssue).where(ValidationIssue.case_id == case.id))
        self._s.execute(delete(Document).where(Document.case_id == case.id))
        self._s.flush()
        for r in results:
            path = Path(r.file_path)
            doc = Document(
                case_id=case.id, doc_type=r.doc_type, file_name=path.name, file_path=str(path),
                sha256=_sha256(path), size_bytes=path.stat().st_size, status=r.status,
                confidence=r.confidence, row_count=r.row_count, sheets=r.sheets, facts=r.facts,
                extracted_paths=r.extracted)
            self._s.add(doc)
            self._s.flush()
            for i in r.issues:
                self._s.add(ValidationIssue(case_id=case.id, document_id=doc.id,
                                            severity=i.severity, code=i.code,
                                            message=i.message[:1000], location=i.location))
        for i in case_issues:
            self._s.add(ValidationIssue(case_id=case.id, severity=i.severity, code=i.code,
                                        message=i.message[:1000], location=i.location))

    @staticmethod
    def _write_report(case_dir: Path, case_ref, results, coverage, case_issues, blocking) -> Path:
        case_dir.mkdir(parents=True, exist_ok=True)
        path = case_dir / "validation_report.json"
        payload = {
            "case_ref": case_ref, "blocking": blocking,
            "coverage": [{"document": c.requirement.title, "state": c.state, "files": c.files}
                         for c in coverage],
            "checklist_issues": [i.__dict__ | {"severity": i.severity.value} for i in case_issues],
            "documents": [{
                "file": Path(r.file_path).name, "doc_type": r.doc_type, "status": r.status.value,
                "confidence": r.confidence, "rows": r.row_count, "sheets": r.sheets, "facts": r.facts,
                "extracted": r.extracted,
                "issues": [i.__dict__ | {"severity": i.severity.value} for i in r.issues],
            } for r in results],
        }
        path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
        return path
