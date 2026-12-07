"""Persistence models. Stage 1 stores cases and an append-only audit trail."""

from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, Enum, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from gst_sahayak.db.base import Base
from gst_sahayak.domain.enums import CaseStatus, CaseType, DocumentStatus, Severity


def _now() -> datetime:
    return datetime.now(UTC)


def _enum(enum_cls):
    return Enum(
        enum_cls,
        native_enum=False,
        length=32,
        values_callable=lambda e: [m.value for m in e],
    )


class Case(Base):
    __tablename__ = "cases"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_ref: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    case_type: Mapped[CaseType] = mapped_column(_enum(CaseType))
    status: Mapped[CaseStatus] = mapped_column(_enum(CaseStatus), default=CaseStatus.CREATED)
    gstin: Mapped[str] = mapped_column(String(15), index=True)
    legal_name: Mapped[str] = mapped_column(String(200))
    trade_name: Mapped[str | None] = mapped_column(String(200))
    financial_year: Mapped[str] = mapped_column(String(7))
    officer_name: Mapped[str] = mapped_column(String(100))
    folder_path: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )

    events: Mapped[list["AuditEvent"]] = relationship(
        back_populates="case", cascade="all, delete-orphan", order_by="AuditEvent.id"
    )
    documents: Mapped[list["Document"]] = relationship(
        back_populates="case", cascade="all, delete-orphan", order_by="Document.id"
    )


class AuditEvent(Base):
    """Append-only record of everything that happens to a case."""

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), index=True)
    event_type: Mapped[str] = mapped_column(String(50))
    actor: Mapped[str] = mapped_column(String(100))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    case: Mapped[Case] = relationship(back_populates="events")


class Document(Base):
    """One recognised document (a file can yield several, e.g. a multi-register workbook)."""

    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), index=True)
    doc_type: Mapped[str | None] = mapped_column(String(40))  # None = unrecognised file
    file_name: Mapped[str] = mapped_column(String(255))
    file_path: Mapped[str] = mapped_column(String(500))
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(Integer)
    status: Mapped[DocumentStatus] = mapped_column(_enum(DocumentStatus))
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    row_count: Mapped[int | None] = mapped_column(Integer)
    sheets: Mapped[list] = mapped_column(JSON, default=list)
    facts: Mapped[dict] = mapped_column(JSON, default=dict)
    extracted_paths: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    case: Mapped[Case] = relationship(back_populates="documents")
    issues: Mapped[list["ValidationIssue"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="ValidationIssue.id"
    )


class ValidationIssue(Base):
    """A finding about a document (document_id set) or about the case checklist (None)."""

    __tablename__ = "validation_issues"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), index=True)
    document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id"), index=True)
    severity: Mapped[Severity] = mapped_column(_enum(Severity))
    code: Mapped[str] = mapped_column(String(50))
    message: Mapped[str] = mapped_column(String(1000))
    location: Mapped[str | None] = mapped_column(String(200))

    document: Mapped[Document | None] = relationship(back_populates="issues")
