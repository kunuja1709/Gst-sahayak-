"""Programmatic Alembic runner.

Databases created by Stage 1 (before migrations existed) are detected and
stamped at the baseline revision so the officer's existing cases are kept.
"""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect

BASELINE_REVISION = "0001"


def _config() -> Config:
    # The database URL is deliberately NOT stored in the config: Alembic's ini parser treats '%'
    # as special, and URLs with Windows drive letters ('C:' -> 'C%3A') break it. The live
    # connection is passed through cfg.attributes instead.
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    return cfg


def upgrade_to_head(engine: Engine) -> None:
    tables = set(inspect(engine).get_table_names())
    with engine.begin() as conn:
        cfg = _config()
        cfg.attributes["connection"] = conn
        if "alembic_version" not in tables and "cases" in tables:
            command.stamp(cfg, BASELINE_REVISION)
        command.upgrade(cfg, "head")
