"""Bring the database up to date with Alembic migrations (run when the backend starts).

- New, empty database: all migrations run, which creates every table.
- Database made before migrations existed (tables, but no "alembic_version" table): it is
  marked as being at the first migration (the baseline, which matches it) instead of
  creating the tables again. Later migrations then run normally.
- After upgrading, the database is compared with app/models.py. A difference means a model
  was changed without a migration; it is logged with the command that creates one.
"""

import logging
from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Engine, inspect

from . import models  # noqa: F401  (registers the tables on Base.metadata)
from .database import Base

log = logging.getLogger("fleetshield")

BACKEND_DIR = Path(__file__).resolve().parent.parent
BASELINE = "0001"


def alembic_config() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    return cfg


def schema_differences(engine: Engine) -> list:
    """What `alembic revision --autogenerate` would put in a new migration (empty = in sync)."""
    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": True})
        return compare_metadata(ctx, Base.metadata)


def upgrade_database(engine: Engine) -> None:
    cfg = alembic_config()
    tables = set(inspect(engine).get_table_names())
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        if "alembic_version" not in tables and "companies" in tables:
            log.info("Database: existing tables found; marking them as migration %s (baseline)", BASELINE)
            command.stamp(cfg, BASELINE)
        command.upgrade(cfg, "head")

    diff = schema_differences(engine)
    if diff:
        log.warning(
            "Database: the models don't match the database (%d difference%s, e.g. %s). If you changed "
            'app/models.py, create a migration: cd backend; alembic revision --autogenerate -m "what changed"',
            len(diff), "" if len(diff) == 1 else "s", diff[0],
        )
