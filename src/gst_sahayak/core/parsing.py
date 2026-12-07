"""Tolerant parsers for the messy values found in GST exports.

All parsers return None for genuinely blank cells and raise ValueError for
values that are present but unusable, so callers can count and report them.
"""

import math
import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

_BLANKS = {"", "-", "–", "—", "na", "n/a", "nil", "none", "nan", "null"}
_DATE_FORMATS = (
    "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d.%m.%Y", "%d-%b-%Y", "%d-%b-%y",
    "%d/%m/%y", "%Y/%m/%d", "%d %b %Y", "%d-%B-%Y",
)
_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def is_blank(value) -> bool:
    if value is None:
        return True
    try:
        if value != value:  # NaN / NaT
            return True
    except Exception:  # noqa: BLE001
        pass
    return isinstance(value, str) and value.strip().lower() in _BLANKS


def parse_amount(value) -> Decimal | None:
    """Parse numbers like 12345.5, '2,83,26,850.14', '(1,200.00)', '₹ 5,000', '18%'."""
    if is_blank(value):
        return None
    if isinstance(value, bool):
        raise ValueError(f"not a number: {value!r}")
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError(f"not a number: {value!r}")
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"not a number: {value!r}")
        return Decimal(str(round(value, 6)))
    text = str(value).strip().replace("₹", "").replace(",", "").replace("%", "").replace(" ", "")
    negative = text.startswith("(") and text.endswith(")")
    if negative:
        text = text[1:-1]
    try:
        number = Decimal(text)
    except InvalidOperation:
        raise ValueError(f"not a number: {value!r}") from None
    if not number.is_finite():
        raise ValueError(f"not a number: {value!r}")
    return -number if negative else number


def parse_date(value) -> date | None:
    if is_blank(value):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if 20000 <= float(value) <= 80000:  # Excel serial date
            return (datetime(1899, 12, 30) + timedelta(days=float(value))).date()
        raise ValueError(f"not a date: {value!r}")
    text = str(value).strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}[ T]\d", text):
        text = text[:10]
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"not a date: {value!r}")


def parse_period(value) -> date | None:
    """Tax period such as "Apr'22", 'Apr-22', 'April 2022', '042022' -> first day of month."""
    if is_blank(value):
        return None
    if isinstance(value, (datetime, date)):
        return date(value.year, value.month, 1)
    text = str(value).strip().replace("'", " ").replace("-", " ").replace("/", " ")
    match = re.match(r"^([A-Za-z]{3})[A-Za-z]*\s*(\d{2}|\d{4})$", text)
    if match and match.group(1).lower() in _MONTHS:
        year = int(match.group(2))
        year += 2000 if year < 100 else 0
        return date(year, _MONTHS[match.group(1).lower()], 1)
    match = re.match(r"^(\d{2})\s*(\d{4})$", text)
    if match and 1 <= int(match.group(1)) <= 12:
        return date(int(match.group(2)), int(match.group(1)), 1)
    raise ValueError(f"not a tax period: {value!r}")


def normalize_header(text) -> str:
    """'Taxable Value (₹)' -> 'taxablevalue' so header variants compare equal."""
    return re.sub(r"[^a-z0-9]+", "", str(text).lower()) if text is not None else ""


def fy_bounds(financial_year: str) -> tuple[date, date]:
    start = int(financial_year[:4])
    return date(start, 4, 1), date(start + 1, 3, 31)
