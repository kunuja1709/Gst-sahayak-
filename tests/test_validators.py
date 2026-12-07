import pytest

from gst_sahayak.domain.validators import (
    gstin_check_char,
    validate_financial_year,
    validate_gstin,
)
from tests.conftest import VALID_GSTIN


def test_valid_gstin_passes_and_is_uppercased():
    assert validate_gstin(VALID_GSTIN.lower()) == VALID_GSTIN


def test_checksum_character():
    assert gstin_check_char(VALID_GSTIN[:14]) == VALID_GSTIN[14]


@pytest.mark.parametrize("bad", ["", "123", "27AAPFU0939F1ZX", "99XXXXX0000X1Z5", "00AAPFU0939F1ZV"])
def test_invalid_gstin_rejected(bad):
    with pytest.raises(ValueError):
        validate_gstin(bad)


@pytest.mark.parametrize("fy", ["2022-23", "2017-18", "2099-00"])
def test_valid_financial_years(fy):
    assert validate_financial_year(fy) == fy


@pytest.mark.parametrize("fy", ["2022-24", "22-23", "2016-17", "2022/23", ""])
def test_invalid_financial_years(fy):
    with pytest.raises(ValueError):
        validate_financial_year(fy)
