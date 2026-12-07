"""Validation result types shared by all validators."""

from dataclasses import dataclass, field
from datetime import date

from gst_sahayak.domain.enums import DocumentStatus, Severity


@dataclass(frozen=True)
class Issue:
    severity: Severity
    code: str
    message: str
    location: str | None = None


@dataclass(frozen=True)
class CaseContext:
    """Facts about the case that documents are checked against."""

    gstin: str
    legal_name: str
    financial_year: str
    fy_start: date
    fy_end: date


def status_from_issues(issues: list[Issue]) -> DocumentStatus:
    if any(i.severity is Severity.ERROR for i in issues):
        return DocumentStatus.INVALID
    if any(i.severity is Severity.WARNING for i in issues):
        return DocumentStatus.VALID_WITH_WARNINGS
    return DocumentStatus.VALID


@dataclass
class DocumentResult:
    file_path: str
    doc_type: str | None
    status: DocumentStatus
    issues: list[Issue] = field(default_factory=list)
    sheets: list[str] = field(default_factory=list)
    row_count: int | None = None
    confidence: float = 0.0
    facts: dict = field(default_factory=dict)
    extracted: dict[str, str] = field(default_factory=dict)  # sheet key -> csv path
