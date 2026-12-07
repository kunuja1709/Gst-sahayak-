"""Case-type registry and document checklists.

Adding Audit or Refund later means adding a CaseTypeSpec here and flipping
`enabled` - no changes to the CLI, services or database are required.

NOTE: the scrutiny checklist below is derived from the officer-supplied
sample documents and requirements. Items marked in `notes` should be
confirmed with GST officers.
"""

from dataclasses import dataclass

from gst_sahayak.core.exceptions import UnsupportedCaseTypeError
from gst_sahayak.domain.enums import CaseType, DocumentType, Necessity, Source


@dataclass(frozen=True)
class DocumentRequirement:
    doc_type: DocumentType
    title: str
    source: Source
    necessity: Necessity
    formats: tuple[str, ...]
    notes: str = ""


@dataclass(frozen=True)
class CaseTypeSpec:
    case_type: CaseType
    label: str
    prefix: str
    enabled: bool
    requirements: tuple[DocumentRequirement, ...] = ()
    disabled_reason: str = ""


_XLS = (".xlsx", ".xls")
_TABLE = (".xlsx", ".xls", ".csv")

SCRUTINY_REQUIREMENTS: tuple[DocumentRequirement, ...] = (
    DocumentRequirement(
        DocumentType.COMPARISON_STATEMENT, "Comparison statement (tax liability & ITC)",
        Source.DEPARTMENT, Necessity.REQUIRED, _XLS,
        "Scrutiny comparison report from the departmental BO system.",
    ),
    DocumentRequirement(
        DocumentType.GSTR1, "GSTR-1 / IFF (summary)", Source.GST_PORTAL, Necessity.REQUIRED,
        (".pdf",), "System-generated PDF for the full financial year.",
    ),
    DocumentRequirement(
        DocumentType.GSTR3B, "GSTR-3B", Source.GST_PORTAL, Necessity.REQUIRED,
        (".pdf",), "All months of the financial year.",
    ),
    DocumentRequirement(
        DocumentType.GSTR2B, "GSTR-2B", Source.GST_PORTAL, Necessity.REQUIRED,
        (".xlsx",), "Consolidated 12-month workbook; a monthly file may be added too.",
    ),
    DocumentRequirement(
        DocumentType.GSTR2A, "GSTR-2A", Source.GST_PORTAL, Necessity.OPTIONAL,
        (".xlsx",), "Not read in this release.",
    ),
    DocumentRequirement(
        DocumentType.GSTR9, "GSTR-9 (annual return)", Source.GST_PORTAL,
        Necessity.IF_APPLICABLE, (".pdf",), "If the taxpayer filed GSTR-9 for the year.",
    ),
    DocumentRequirement(
        DocumentType.GSTR9C, "GSTR-9C (reconciliation statement)", Source.GST_PORTAL,
        Necessity.IF_APPLICABLE, (".pdf",), "Only where applicable to the taxpayer.",
    ),
    DocumentRequirement(
        DocumentType.SALES_REGISTER, "Sales / supply register", Source.TAXPAYER,
        Necessity.REQUIRED, _TABLE, "Invoice-wise outward supplies (the REGISTER FORMAT workbook can hold several registers).",
    ),
    DocumentRequirement(
        DocumentType.ITC_REGISTER, "Purchase / ITC register", Source.TAXPAYER,
        Necessity.REQUIRED, _TABLE, "Include Section 17(5) ineligible flag and 3B claim month.",
    ),
    DocumentRequirement(
        DocumentType.RCM_REGISTER, "RCM register", Source.TAXPAYER,
        Necessity.REQUIRED, _TABLE, "A nil register should still be provided.",
    ),
    DocumentRequirement(
        DocumentType.CREDIT_NOTE_REGISTER, "Credit note register", Source.TAXPAYER,
        Necessity.OPTIONAL, _TABLE,
    ),
    DocumentRequirement(
        DocumentType.EXPORT_REGISTER, "Export register", Source.TAXPAYER,
        Necessity.OPTIONAL, _TABLE,
    ),
    DocumentRequirement(
        DocumentType.ITC_REVERSAL_REGISTER, "ITC reversal register", Source.TAXPAYER,
        Necessity.OPTIONAL, _TABLE,
    ),
)

CASE_TYPE_REGISTRY: dict[CaseType, CaseTypeSpec] = {
    CaseType.SCRUTINY: CaseTypeSpec(
        CaseType.SCRUTINY, "Scrutiny of returns (Section 61)", "SCR", True,
        SCRUTINY_REQUIREMENTS,
    ),
    CaseType.AUDIT: CaseTypeSpec(
        CaseType.AUDIT, "Audit (Section 65)", "AUD", False,
        disabled_reason="Planned for a later release.",
    ),
    CaseType.REFUND: CaseTypeSpec(
        CaseType.REFUND, "Refund verification", "REF", False,
        disabled_reason="Planned for a later release.",
    ),
}


def get_case_spec(case_type: CaseType) -> CaseTypeSpec:
    spec = CASE_TYPE_REGISTRY[case_type]
    if not spec.enabled:
        raise UnsupportedCaseTypeError(
            f"{spec.label} is not available yet. {spec.disabled_reason}"
        )
    return spec
