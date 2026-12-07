"""Pydantic models describing data that crosses the application boundary."""

from pydantic import BaseModel, ConfigDict, field_validator

from gst_sahayak.domain.enums import CaseType
from gst_sahayak.domain.validators import (
    validate_financial_year,
    validate_gstin,
    validate_non_empty,
)


class NewCase(BaseModel):
    model_config = ConfigDict(frozen=True)

    case_type: CaseType
    gstin: str
    legal_name: str
    trade_name: str | None = None
    financial_year: str
    officer_name: str

    @field_validator("gstin")
    @classmethod
    def _gstin(cls, v: str) -> str:
        return validate_gstin(v)

    @field_validator("financial_year")
    @classmethod
    def _fy(cls, v: str) -> str:
        return validate_financial_year(v)

    @field_validator("legal_name")
    @classmethod
    def _legal_name(cls, v: str) -> str:
        return validate_non_empty(v, "Legal name")

    @field_validator("officer_name")
    @classmethod
    def _officer(cls, v: str) -> str:
        return validate_non_empty(v, "Officer name", max_len=100)

    @field_validator("trade_name")
    @classmethod
    def _trade(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        return validate_non_empty(v, "Trade name")
