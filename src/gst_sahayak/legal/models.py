"""Typed schema for the versioned Legal Master.

Every rule carries its legal source and a verification status, so each finding
the application later produces can be traced to a rule and its evidence.
"""

from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Verification(StrEnum):
    VERIFIED_PRIMARY = "verified_primary"  # read in an official CBIC / GST Council document
    VERIFIED_SECONDARY = "verified_secondary"  # consistent across reputable secondary sources
    NEEDS_CONFIRMATION = "needs_confirmation"  # an officer / the bare Act must confirm before use


class Provenance(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    citation: str
    source_urls: tuple[str, ...] = ()
    verification: Verification
    verified_on: date
    notes: str = ""


class LegalRule(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    series: str  # versions of the same rule share a series; their date ranges must not overlap
    provision: str
    description: str
    effective_from: date
    effective_to: date | None = None
    provenance: Provenance

    @model_validator(mode="after")
    def _dates_ordered(self):
        if self.effective_to and self.effective_to < self.effective_from:
            raise ValueError(f"{self.id}: effective_to is before effective_from")
        return self

    def covers(self, on: date) -> bool:
        return self.effective_from <= on and (self.effective_to is None or on <= self.effective_to)


class InterestRate(LegalRule):
    rate_percent: Decimal = Field(gt=0, le=100)


class DueDateRule(LegalRule):
    return_type: Literal["gstr1", "gstr3b"]
    filer: Literal["monthly", "qrmp_22", "qrmp_24"]
    day_of_month: int = Field(ge=1, le=28)
    state_codes: tuple[str, ...] = ()  # only for the QRMP state groups


class DueDateExtension(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    return_type: Literal["gstr1", "gstr3b"]
    tax_period: date  # first day of the month
    filers: tuple[str, ...]
    new_due_date: date
    provenance: Provenance


class ItcTimeLimit(LegalRule):
    """Section 16(4): deadline = fixed date after FY end, or annual return date if earlier."""

    fixed_month: int = Field(ge=1, le=12)
    fixed_day: int = Field(ge=1, le=31)
    invoice_fy_from: str  # first financial year (e.g. '2022-23') this version is encoded for


class ItcCondition(LegalRule):
    clause: str
    automatable: bool
    evidence: tuple[str, ...] = ()  # documents that evidence this condition


class BlockedCredit(LegalRule):
    clause: str
    title: str
    exceptions: tuple[str, ...] = ()


class PendingItem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    topic: str
    question: str
    why_it_matters: str
