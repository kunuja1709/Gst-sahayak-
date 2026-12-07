from datetime import date, datetime
from decimal import Decimal

import pytest

from gst_sahayak.core.parsing import fy_bounds, parse_amount, parse_date, parse_period


@pytest.mark.parametrize("raw,expected", [
    ("2,83,26,850.14", Decimal("28326850.14")), ("(1,200.00)", Decimal("-1200.00")),
    ("₹ 5,000", Decimal("5000")), ("18%", Decimal("18")), (12, Decimal(12)),
    (0.1 + 0.2, Decimal("0.3")), ("-", None), ("", None), (None, None), (float("nan"), None),
])
def test_parse_amount(raw, expected):
    assert parse_amount(raw) == expected


@pytest.mark.parametrize("bad", ["abc", "12abc", float("inf"), True])
def test_parse_amount_rejects_garbage(bad):
    with pytest.raises(ValueError):
        parse_amount(bad)


@pytest.mark.parametrize("raw,expected", [
    ("11/04/2022", date(2022, 4, 11)), ("2022-06-30 00:00:00", date(2022, 6, 30)),
    (datetime(2023, 1, 5, 10), date(2023, 1, 5)), ("05-Jan-2023", date(2023, 1, 5)),
    (44652, date(2022, 4, 1)), (None, None), ("", None),
])
def test_parse_date(raw, expected):
    assert parse_date(raw) == expected


def test_parse_date_rejects_garbage():
    with pytest.raises(ValueError):
        parse_date("not a date")


@pytest.mark.parametrize("raw", ["Apr'22", "Apr-22", "April 2022", "042022", date(2022, 4, 20)])
def test_parse_period(raw):
    assert parse_period(raw) == date(2022, 4, 1)


def test_fy_bounds():
    assert fy_bounds("2022-23") == (date(2022, 4, 1), date(2023, 3, 31))
