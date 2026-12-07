import pytest

from gst_sahayak.core.exceptions import UnsupportedCaseTypeError
from gst_sahayak.domain.checklist import get_case_spec
from gst_sahayak.domain.enums import CaseType, Necessity


def test_scrutiny_checklist_has_required_core_documents():
    reqs = get_case_spec(CaseType.SCRUTINY).requirements
    required = {r.doc_type.value for r in reqs if r.necessity is Necessity.REQUIRED}
    assert {"gstr1", "gstr3b", "gstr2b", "sales_register", "itc_register",
            "rcm_register"} <= required


@pytest.mark.parametrize("case_type", [CaseType.AUDIT, CaseType.REFUND])
def test_other_case_types_not_enabled_yet(case_type):
    with pytest.raises(UnsupportedCaseTypeError):
        get_case_spec(case_type)
