"""Bring the database schema up to date on startup.

* Fresh database            -> run every migration (creates all tables).
* Pre-Alembic database      -> tables already exist (made by create_all in v1.0)
                               but there is no alembic_version table: stamp it at
                               the baseline, then apply the newer migrations.
* Already-migrated database -> apply any pending migrations.
"""
import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from app.database import engine

logger = logging.getLogger(__name__)

BASELINE = "0001_baseline"
_MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def _config(connection) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(_MIGRATIONS_DIR))
    cfg.attributes["connection"] = connection
    cfg.attributes["skip_logging"] = True
    return cfg


def run_migrations() -> None:
    with engine.begin() as conn:
        tables = set(inspect(conn).get_table_names())
        cfg = _config(conn)
        if "alembic_version" not in tables and "users" in tables:
            logger.info("Existing pre-migration database found; stamping at %s", BASELINE)
            command.stamp(cfg, BASELINE)
        command.upgrade(cfg, "head")
