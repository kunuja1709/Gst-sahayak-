"""Shared enumerations. Using enums (not raw strings) prevents typo bugs."""

from enum import StrEnum


class CaseType(StrEnum):
    SCRUTINY = "scrutiny"
    AUDIT = "audit"
    REFUND = "refund"


class CaseStatus(StrEnum):
    CREATED = "created"
    FOLDER_ATTACHED = "folder_attached"
    DOCUMENTS_VALIDATED = "documents_validated"
    PROCESSED = "processed"
    UNDER_REVIEW = "under_review"
    CLOSED = "closed"


class Source(StrEnum):
    GST_PORTAL = "GST portal"
    DEPARTMENT = "Departmental system (BO)"
    TAXPAYER = "Taxpayer / company"


class Necessity(StrEnum):
    REQUIRED = "Required"
    IF_APPLICABLE = "If applicable"
    OPTIONAL = "Optional"


class DocumentType(StrEnum):
    COMPARISON_STATEMENT = "comparison_statement"
    GSTR1 = "gstr1"
    GSTR3B = "gstr3b"
    GSTR2B = "gstr2b"
    GSTR2A = "gstr2a"
    GSTR9 = "gstr9"
    GSTR9C = "gstr9c"
    SALES_REGISTER = "sales_register"
    ITC_REGISTER = "itc_register"
    RCM_REGISTER = "rcm_register"
    CREDIT_NOTE_REGISTER = "credit_note_register"
    ITC_REVERSAL_REGISTER = "itc_reversal_register"
    EXPORT_REGISTER = "export_register"


class Severity(StrEnum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class DocumentStatus(StrEnum):
    VALID = "valid"
    VALID_WITH_WARNINGS = "valid_with_warnings"
    INVALID = "invalid"
    UNRECOGNIZED = "unrecognized"


class Kind(StrEnum):
    TEXT = "text"
    GSTIN = "gstin"
    DATE = "date"
    AMOUNT = "amount"
    PERIOD = "period"
