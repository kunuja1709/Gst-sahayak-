from datetime import date
from decimal import Decimal

import pytest
import yaml

from gst_sahayak.legal import calculations as calc
from gst_sahayak.legal.master import LegalMaster, LegalMasterError, RuleNotFoundError
from gst_sahayak.legal.models import Verification


@pytest.fixture(scope="module")
def master():
    return LegalMaster.load()


def test_master_loads_and_every_rule_has_a_source(master):
    assert master.all_rules()
    for rule in master.all_rules():
        assert rule.provenance.citation and rule.provenance.source_urls, rule.id
    assert master.pending, "open questions must stay visible"


def test_section_17_5_catalogue_covers_all_clauses_for_fy_2022_23(master):
    clauses = {b.clause for b in master.blocked_credits(date(2022, 10, 1))}
    assert clauses == {"(a)", "(aa)", "(ab)", "(b)", "(c)", "(d)", "(e)", "(f)", "(g)", "(h)", "(i)"}
    d = next(b for b in master.blocked if b.clause == "(d)")
    assert "plant and machinery" in d.description


def test_unconfirmed_items_are_flagged_not_hidden(master):
    b = next(r for r in master.blocked if r.clause == "(b)")
    assert b.provenance.verification is Verification.NEEDS_CONFIRMATION
    assert master.verification_summary()[Verification.NEEDS_CONFIRMATION] >= 2


def test_interest_rates_and_provenance(master):
    rate = master.interest_rate("interest.delayed_payment", date(2023, 1, 15))
    assert rate.rate_percent == Decimal(18)
    assert rate.provenance.verification is Verification.VERIFIED_PRIMARY


def test_dates_before_coverage_are_refused(master):
    with pytest.raises(RuleNotFoundError):
        master.interest_rate("interest.delayed_payment", date(2020, 1, 1))
    with pytest.raises(RuleNotFoundError):
        calc.due_date(master, "gstr3b", date(2021, 5, 1))


@pytest.mark.parametrize("period,expected", [
    (date(2022, 5, 1), date(2022, 6, 20)),
    (date(2022, 12, 1), date(2023, 1, 20)),   # year rollover
    (date(2023, 3, 1), date(2023, 4, 20)),
])
def test_monthly_gstr3b_due_dates(master, period, expected):
    result = calc.due_date(master, "gstr3b", period)
    assert result.due_date == expected and not result.extended
    assert result.references and result.assumptions


def test_april_2022_extension_is_applied_with_its_notification(master):
    result = calc.due_date(master, "gstr3b", date(2022, 4, 1))
    assert result.due_date == date(2022, 5, 24) and result.extended
    assert any("05/2022" in r.citation for r in result.references)


def test_qrmp_due_dates_by_state(master):
    assert calc.qrmp_filer_for_state(master, "27") == "qrmp_22"   # Maharashtra
    assert calc.qrmp_filer_for_state(master, "07") == "qrmp_24"   # Delhi
    q1 = date(2022, 6, 1)  # quarter Apr-Jun is identified by its last month
    assert calc.due_date(master, "gstr3b", q1, "qrmp_22").due_date == date(2022, 7, 22)
    assert calc.due_date(master, "gstr3b", q1, "qrmp_24").due_date == date(2022, 7, 24)


def test_days_late_and_interest_hand_calculation(master):
    assert calc.days_late(date(2022, 5, 20), date(2022, 6, 1)) == 12
    assert calc.days_late(date(2022, 5, 20), date(2022, 5, 20)) == 0
    assert calc.days_late(date(2022, 5, 20), date(2022, 5, 1)) == 0  # paid early: no interest
    # 1,00,000 x 18% x 10 / 365 = 493.150684...
    assert calc.simple_interest(Decimal(100000), Decimal(18), 10) == Decimal("493.15")
    assert calc.simple_interest(Decimal("50000"), Decimal(18), 0) == Decimal("0.00")
    result = calc.delayed_payment_interest(master, Decimal(100000), date(2022, 6, 20), date(2022, 6, 30))
    assert result.amount == Decimal("493.15") and result.days == 10
    assert result.references[0].rule_id == "INT_50_1_RATE" and result.assumptions


def test_interest_rounding_is_half_up():
    # 1 x 18% x 365/365 = 0.18 exactly; 10 x 18% x 1 / 365 = 0.0049315 -> 0.00
    assert calc.simple_interest(Decimal(10), Decimal(18), 1) == Decimal("0.00")
    assert calc.simple_interest(Decimal("2000"), Decimal(18), 5) == Decimal("4.93")  # 4.9315


@pytest.mark.parametrize("annual_return,expected,via", [
    (None, date(2023, 11, 30), "fixed_date"),
    (date(2023, 10, 15), date(2023, 10, 15), "annual_return"),
    (date(2023, 12, 31), date(2023, 11, 30), "fixed_date"),
])
def test_section_16_4_deadline_for_fy_2022_23(master, annual_return, expected, via):
    result = calc.itc_availment_deadline(master, "2022-23", annual_return)
    assert (result.deadline, result.via) == (expected, via)
    assert result.references[0].rule_id == "ITC_16_4_FROM_OCT_2022"


def test_section_16_4_refuses_unencoded_years(master):
    with pytest.raises(RuleNotFoundError):
        calc.itc_availment_deadline(master, "2021-22")


def test_overlapping_versions_are_rejected(tmp_path):
    import shutil

    from gst_sahayak.legal.master import DATA_DIR
    shutil.copytree(DATA_DIR, tmp_path / "d")
    path = tmp_path / "d" / "interest.yaml"
    rules = yaml.safe_load(path.read_text(encoding="utf-8"))
    clone = dict(rules[0], id="INT_DUP")
    clone["effective_from"] = date(2023, 1, 1)  # overlaps the open-ended first version
    path.write_text(yaml.safe_dump(rules + [clone]), encoding="utf-8")
    with pytest.raises(LegalMasterError, match="Overlapping"):
        LegalMaster.load(tmp_path / "d")


def test_missing_source_or_bad_schema_is_rejected(tmp_path):
    import shutil

    from gst_sahayak.legal.master import DATA_DIR
    shutil.copytree(DATA_DIR, tmp_path / "d")
    path = tmp_path / "d" / "interest.yaml"
    rules = yaml.safe_load(path.read_text(encoding="utf-8"))
    rules[0]["rate_percent"] = 500  # impossible rate
    path.write_text(yaml.safe_dump(rules), encoding="utf-8")
    with pytest.raises(LegalMasterError):
        LegalMaster.load(tmp_path / "d")
