from datetime import date
from decimal import Decimal

import pandas as pd

from gst_sahayak.domain.enums import Kind
from gst_sahayak.extraction.store import ExtractionStore, slug


def test_round_trip_keeps_exact_decimals_dates_and_blanks(tmp_path):
    df = pd.DataFrame({"_row": [5, 6], "gstin": ["27AAA", None],
                       "doc_date": [date(2022, 4, 11), None],
                       "taxable_value": [Decimal("12345678.90"), None]})
    store = ExtractionStore(tmp_path)
    path = store.save("t", df)
    back = ExtractionStore.load(path, {"gstin": Kind.GSTIN, "doc_date": Kind.DATE,
                                       "taxable_value": Kind.AMOUNT})
    assert back["taxable_value"][0] == Decimal("12345678.90") and back["taxable_value"][1] is None
    assert back["doc_date"][0] == date(2022, 4, 11) and back["gstin"][1] is None
    assert list(back["_row"]) == [5, 6]


def test_slug():
    assert slug("REGISTER FORMAT (2).xlsx") == "register-format-2-xlsx"
