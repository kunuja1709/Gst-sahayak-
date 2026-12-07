"""Persist normalised tables as CSV (money as exact strings) and load them back typed."""

import re
from pathlib import Path

import pandas as pd

from gst_sahayak.core.parsing import parse_amount, parse_date
from gst_sahayak.domain.enums import Kind


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "file"


class ExtractionStore:
    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir

    def save(self, name: str, df: pd.DataFrame) -> Path:
        self.base_dir.mkdir(parents=True, exist_ok=True)
        path = self.base_dir / f"{name}.csv"
        df.to_csv(path, index=False, encoding="utf-8")
        return path

    @staticmethod
    def load(path: Path, kinds: dict[str, Kind]) -> pd.DataFrame:
        """Reload a saved table; amounts become Decimal, dates become date objects."""
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
        converters = {Kind.AMOUNT: parse_amount, Kind.DATE: parse_date, Kind.PERIOD: parse_date}
        for column, kind in kinds.items():
            if column not in df.columns:
                continue
            convert = converters.get(kind, lambda v: v or None)
            # build explicitly as object dtype so blanks stay None (not NaN)
            df[column] = pd.Series([convert(v) for v in df[column]], dtype=object, index=df.index)
        if "_row" in df.columns:
            df["_row"] = df["_row"].astype(int)
        return df
