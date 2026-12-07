"""Deterministic legal calculations. Money uses Decimal; every result lists its legal basis."""

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from gst_sahayak.core.parsing import fy_bounds
from gst_sahayak.legal.master import (
    COVERAGE_START,
    LegalMaster,
    LegalReference,
    RuleNotFoundError,
    reference_for,
)
from gst_sahayak.legal.models import Verification

DAY_COUNT_BASIS = 365  # ASSUMPTION - see pending item P_INTEREST_CONVENTIONS
_TWO_PLACES = Decimal("0.01")

# Tax periods whose due dates follow the 22nd-day group are decided by the state code of the GSTIN.


@dataclass(frozen=True)
class DueDate:
    due_date: date
    references: tuple[LegalReference, ...]
    assumptions: tuple[str, ...] = ()
    extended: bool = False


@dataclass(frozen=True)
class InterestResult:
    amount: Decimal
    days: int
    rate_percent: Decimal
    references: tuple[LegalReference, ...]
    assumptions: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class ItcDeadline:
    deadline: date
    via: str  # 'fixed_date' or 'annual_return'
    references: tuple[LegalReference, ...]


def _month_after(period_end_month: date) -> date:
    year = period_end_month.year + (period_end_month.month // 12)
    return date(year, period_end_month.month % 12 + 1, 1)


def qrmp_filer_for_state(master: LegalMaster, state_code: str) -> str:
    group_22 = next(r for r in master.due_rules if r.filer == "qrmp_22")
    return "qrmp_22" if state_code in group_22.state_codes else "qrmp_24"


def due_date(master: LegalMaster, return_type: str, tax_period: date, filer: str = "monthly") -> DueDate:
    """Due date of a return. `tax_period` is the first day of the month the return covers
    (for a QRMP quarter pass the quarter's last month)."""
    if tax_period < COVERAGE_START:
        raise RuleNotFoundError(f"Due dates are encoded from {COVERAGE_START} onwards.")
    rule = master.due_date_rule(return_type, filer, tax_period)
    base = _month_after(tax_period).replace(day=rule.day_of_month)
    refs = [reference_for(rule)]
    assumptions = ["Only verified due-date extensions are applied; the list for the year may be incomplete."]
    extension = master.extension_for(return_type, tax_period, filer)
    if extension:
        refs.append(LegalReference(extension.id, f"Extension for {tax_period:%b %Y}",
                                   extension.provenance.citation, extension.provenance.verification))
        return DueDate(extension.new_due_date, tuple(refs), tuple(assumptions), extended=True)
    return DueDate(base, tuple(refs), tuple(assumptions))


def days_late(due: date, paid: date) -> int:
    """Days from the day after the due date up to and including the payment date."""
    return max((paid - due).days, 0)


def simple_interest(principal: Decimal, rate_percent: Decimal, days: int) -> Decimal:
    if principal < 0 or days < 0:
        raise ValueError("principal and days must be non-negative")
    raw = principal * rate_percent / Decimal(100) * Decimal(days) / Decimal(DAY_COUNT_BASIS)
    return raw.quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)


def delayed_payment_interest(master: LegalMaster, tax: Decimal, due: date, paid: date) -> InterestResult:
    rate = master.interest_rate("interest.delayed_payment", paid)
    days = days_late(due, paid)
    return InterestResult(
        simple_interest(tax, rate.rate_percent, days), days, rate.rate_percent,
        (reference_for(rate),),
        (f"{DAY_COUNT_BASIS}-day year; days counted from the day after the due date to the payment date.",
         "Interest base (gross vs net cash liability, Rule 88B) is decided by the calling process."),
    )


def itc_availment_deadline(master: LegalMaster, invoice_fy: str,
                           annual_return_filed_on: date | None = None) -> ItcDeadline:
    """Section 16(4): earlier of 30 Nov after the FY ends and the annual return date."""
    fy_start, fy_end = fy_bounds(invoice_fy)
    if fy_start < COVERAGE_START:
        raise RuleNotFoundError(f"Section 16(4) deadlines are encoded for FY 2022-23 onwards, not {invoice_fy}.")
    rule = master.itc_time_limit(fy_end + timedelta(days=1))
    fixed = date(fy_end.year, rule.fixed_month, rule.fixed_day)
    refs = (reference_for(rule),)
    if annual_return_filed_on and annual_return_filed_on < fixed:
        return ItcDeadline(annual_return_filed_on, "annual_return", refs)
    return ItcDeadline(fixed, "fixed_date", refs)


def needs_confirmation(references: tuple[LegalReference, ...]) -> bool:
    return any(r.verification is Verification.NEEDS_CONFIRMATION for r in references)
