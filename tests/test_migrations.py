from sqlalchemy import inspect, text

from gst_sahayak.core.config import Settings
from gst_sahayak.db.base import Base
from gst_sahayak.db.migrate import upgrade_to_head
from gst_sahayak.db.models import AuditEvent, Case
from gst_sahayak.db.session import make_engine


def test_fresh_database_reaches_head(tmp_path):
    engine = make_engine(Settings(data_dir=tmp_path))
    upgrade_to_head(engine)
    tables = set(inspect(engine).get_table_names())
    assert {"cases", "audit_events", "documents", "validation_issues", "alembic_version"} <= tables
    upgrade_to_head(engine)  # idempotent
    with engine.connect() as conn:
        assert conn.execute(text("select version_num from alembic_version")).scalar() == "0002"


def test_stage1_database_is_upgraded_without_losing_cases(tmp_path):
    engine = make_engine(Settings(data_dir=tmp_path))
    # Stage 1 created its two tables directly, with no migration history
    Base.metadata.create_all(engine, tables=[Case.__table__, AuditEvent.__table__])
    with engine.begin() as conn:
        conn.execute(text(
            "insert into cases (case_ref, case_type, status, gstin, legal_name, financial_year, "
            "officer_name, created_at, updated_at) values ('SCR-202223-0001','scrutiny','created',"
            "'27AABCI2357N1ZA','VENTIVE','2022-23','Officer','2026-10-23','2026-10-23')"))
    upgrade_to_head(engine)
    with engine.connect() as conn:
        assert conn.execute(text("select count(*) from cases")).scalar() == 1
        assert conn.execute(text("select version_num from alembic_version")).scalar() == "0002"
    assert "documents" in inspect(engine).get_table_names()


def test_paths_with_percent_space_and_unicode_do_not_break_migrations(tmp_path):
    """Regression: a '%' (e.g. from 'C:' being URL-encoded on Windows) crashed Alembic's config."""
    tricky = tmp_path / "Kunal Dawkhar (100% test) ₹"
    engine = make_engine(Settings(data_dir=tricky))
    upgrade_to_head(engine)
    assert "documents" in inspect(engine).get_table_names()
