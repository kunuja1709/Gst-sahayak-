"""Pure validation functions, reused by pydantic models and the CLI.

Each function either returns a cleaned value or raises ValueError with a
message that is safe to show directly to the officer.
"""

import re

_GSTIN_RE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
_CHARSET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
# 01-38 are state/UT codes, 97 = Other Territory, 99 = Centre jurisdiction
_VALID_STATE_CODES = {f"{n:02d}" for n in range(1, 39)} | {"97", "99"}
_FY_RE = re.compile(r"^(\d{4})-(\d{2})$")


def gstin_check_char(first14: str) -> str:
    """Compute the GSTIN checksum character for the first 14 characters."""
    total = 0
    for i, ch in enumerate(first14):
        product = _CHARSET.index(ch) * (1 if i % 2 == 0 else 2)
        total += product // 36 + product % 36
    return _CHARSET[(36 - total % 36) % 36]


def validate_gstin(value: str) -> str:
    gstin = value.strip().upper()
    if not _GSTIN_RE.match(gstin):
        raise ValueError("GSTIN must be 15 characters in the standard GSTIN format.")
    if gstin[:2] not in _VALID_STATE_CODES:
        raise ValueError(f"Unknown state code '{gstin[:2]}' in GSTIN.")
    if gstin_check_char(gstin[:14]) != gstin[14]:
        raise ValueError("GSTIN check digit is invalid - please re-check for typing errors.")
    return gstin


def validate_financial_year(value: str) -> str:
    fy = value.strip()
    match = _FY_RE.match(fy)
    if not match:
        raise ValueError("Financial year must look like 2022-23.")
    start, end = int(match.group(1)), int(match.group(2))
    if end != (start + 1) % 100:
        raise ValueError("Financial year end must follow the start year (e.g. 2022-23).")
    if not 2017 <= start <= 2100:
        raise ValueError("GST came into force in 2017; financial year must be 2017-18 or later.")
    return fy


def validate_non_empty(value: str, label: str, max_len: int = 200) -> str:
    cleaned = " ".join(value.split())
    if not cleaned:
        raise ValueError(f"{label} cannot be empty.")
    if len(cleaned) > max_len:
        raise ValueError(f"{label} is too long (max {max_len} characters).")
    return cleaned


def is_valid_gstin_format(value: str) -> bool:
    return bool(_GSTIN_RE.match(value.strip().upper())) and value.strip().upper()[:2] in _VALID_STATE_CODES


def gstin_checksum_ok(value: str) -> bool:
    v = value.strip().upper()
    return len(v) == 15 and gstin_check_char(v[:14]) == v[14]
