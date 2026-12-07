import pytest

from gst_sahayak.core.config import Settings, get_settings
from gst_sahayak.db.migrate import upgrade_to_head
from gst_sahayak.db.session import make_engine, session_scope
from tests.helpers import TAXPAYER

VALID_GSTIN = TAXPAYER  # valid check digit; synthetic, not a real taxpayer


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("GST_SAHAYAK_DATA_DIR", str(tmp_path / "data"))
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def settings(tmp_path):
    return Settings(data_dir=tmp_path / "db")


@pytest.fixture
def engine(settings):
    eng = make_engine(settings)
    upgrade_to_head(eng)
    return eng


@pytest.fixture
def session(engine):
    with session_scope(engine) as s:
        yield s


@pytest.fixture
def docs_folder(tmp_path):
    from tests.helpers import build_case_folder
    return build_case_folder(tmp_path / "docs")
