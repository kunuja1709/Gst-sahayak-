"""Legal Master: loads, validates and queries the versioned legal data."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import yaml
from pydantic import TypeAdapter

from gst_sahayak.core.exceptions import GSTSahayakError
from gst_sahayak.legal.models import (
    BlockedCredit,
    DueDateExtension,
    DueDateRule,
    InterestRate,
    ItcCondition,
    ItcTimeLimit,
    LegalRule,
    PendingItem,
    Verification,
)

DATA_DIR = Path(__file__).parent / "data"
COVERAGE_START = date(2022, 4, 1)  # first financial year the data is encoded for (FY 2022-23)


class LegalMasterError(GSTSahayakError):
    """The legal data is malformed (bad schema, duplicate ids, overlapping versions)."""


class RuleNotFoundError(GSTSahayakError):
    """No encoded rule covers the requested date or series."""


@dataclass(frozen=True)
class LegalReference:
    """Evidence trail attached to every calculated result."""

    rule_id: str
    provision: str
    citation: str
    verification: Verification


def reference_for(rule) -> LegalReference:
    return LegalReference(rule.id, rule.provision, rule.provenance.citation,
                          rule.provenance.verification)


def _load_yaml(path: Path):
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise LegalMasterError(f"Cannot read {path.name}: {exc}") from exc


def _parse(model, items, source: str):
    try:
        return TypeAdapter(list[model]).validate_python(items or [])
    except Exception as exc:  # noqa: BLE001 - pydantic errors become one clear message
        raise LegalMasterError(f"{source}: {exc}") from exc


class LegalMaster:
    def __init__(self, *, interest, due_rules, extensions, time_limits, conditions, blocked, pending):
        self.interest: list[InterestRate] = interest
        self.due_rules: list[DueDateRule] = due_rules
        self.extensions: list[DueDateExtension] = extensions
        self.time_limits: list[ItcTimeLimit] = time_limits
        self.conditions: list[ItcCondition] = conditions
        self.blocked: list[BlockedCredit] = blocked
        self.pending: list[PendingItem] = pending
        self._validate()

    @classmethod
    def load(cls, data_dir: Path = DATA_DIR) -> "LegalMaster":
        due = _load_yaml(data_dir / "due_dates.yaml")
        itc = _load_yaml(data_dir / "itc_rules.yaml")
        return cls(
            interest=_parse(InterestRate, _load_yaml(data_dir / "interest.yaml"), "interest.yaml"),
            due_rules=_parse(DueDateRule, due.get("rules"), "due_dates.yaml/rules"),
            extensions=_parse(DueDateExtension, due.get("extensions"), "due_dates.yaml/extensions"),
            time_limits=_parse(ItcTimeLimit, itc.get("time_limits"), "itc_rules.yaml/time_limits"),
            conditions=_parse(ItcCondition, itc.get("conditions"), "itc_rules.yaml/conditions"),
            blocked=_parse(BlockedCredit, _load_yaml(data_dir / "blocked_credits.yaml"),
                           "blocked_credits.yaml"),
            pending=_parse(PendingItem, _load_yaml(data_dir / "pending.yaml"), "pending.yaml"),
        )

    # ---- integrity -----------------------------------------------------------------
    def all_rules(self) -> list[LegalRule]:
        return [*self.interest, *self.due_rules, *self.time_limits, *self.conditions, *self.blocked]

    def _validate(self) -> None:
        ids = [r.id for r in self.all_rules()] + [e.id for e in self.extensions]
        dupes = {i for i in ids if ids.count(i) > 1}
        if dupes:
            raise LegalMasterError(f"Duplicate rule ids: {sorted(dupes)}")
        by_series: dict[str, list[LegalRule]] = defaultdict(list)
        for rule in self.all_rules():
            by_series[rule.series].append(rule)
        for series, versions in by_series.items():
            versions.sort(key=lambda r: r.effective_from)
            for earlier, later in zip(versions, versions[1:], strict=False):
                if earlier.effective_to is None or earlier.effective_to >= later.effective_from:
                    raise LegalMasterError(
                        f"Overlapping versions in series '{series}': {earlier.id} and {later.id}")

    # ---- lookups -------------------------------------------------------------------
    @staticmethod
    def _effective(rules, series: str, on: date):
        matches = [r for r in rules if r.series == series and r.covers(on)]
        if not matches:
            raise RuleNotFoundError(
                f"No rule '{series}' is encoded for {on}. The Legal Master covers dates from "
                f"{COVERAGE_START}; send this item for manual review.")
        return matches[0]

    def interest_rate(self, series: str, on: date) -> InterestRate:
        return self._effective(self.interest, series, on)

    def due_date_rule(self, return_type: str, filer: str, on: date) -> DueDateRule:
        series = f"due.{return_type}.{filer}"
        return self._effective(self.due_rules, series, on)

    def extension_for(self, return_type: str, tax_period: date, filer: str) -> DueDateExtension | None:
        return next((e for e in self.extensions
                     if e.return_type == return_type and e.tax_period == tax_period
                     and filer in e.filers), None)

    def itc_time_limit(self, on: date) -> ItcTimeLimit:
        return self._effective(self.time_limits, "itc.availment_time_limit", on)

    def blocked_credits(self, on: date) -> list[BlockedCredit]:
        return [b for b in self.blocked if b.covers(on)]

    def itc_conditions(self, on: date) -> list[ItcCondition]:
        return [c for c in self.conditions if c.covers(on)]

    # ---- transparency --------------------------------------------------------------
    def verification_summary(self) -> dict[Verification, int]:
        counts = {v: 0 for v in Verification}
        provs = [r.provenance for r in self.all_rules()] + [e.provenance for e in self.extensions]
        for prov in provs:
            counts[prov.verification] += 1
        return counts
