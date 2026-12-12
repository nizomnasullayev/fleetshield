"""Alembic migrations: they build the same database as the models, and old databases are adopted."""

from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text

from app.database import engine as app_engine
from app.migrate import BASELINE, alembic_config, schema_differences, upgrade_database


def _version(engine) -> str:
    with engine.connect() as conn:
        return conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()


def _head() -> str:
    return ScriptDirectory.from_config(alembic_config()).get_current_head()


def test_test_database_was_built_by_migrations(client):  # client: the app has started
    assert _version(app_engine) == _head()
    assert schema_differences(app_engine) == []


def test_new_database(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path}/new.db")
    upgrade_database(engine)
    assert _version(engine) == _head()
    assert schema_differences(engine) == []  # migrations == models: no change was left without a migration


def test_downgrade_and_upgrade_again(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path}/roundtrip.db")
    upgrade_database(engine)
    cfg = alembic_config()
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "base")
    assert set(inspect(engine).get_table_names()) == {"alembic_version"}
    upgrade_database(engine)
    assert schema_differences(engine) == []


def test_database_from_before_migrations_is_adopted(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path}/old.db")
    # The tables as they were when Alembic arrived (the baseline), but without alembic_version:
    # how the backend made them before, with create_all().
    cfg = alembic_config()
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, BASELINE)
        conn.execute(text("DROP TABLE alembic_version"))
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO companies (name, created_at) VALUES ('Kept Co', '2026-12-01')"))
        # The old startup code added columns to existing tables but not their indexes
        conn.execute(text("DROP INDEX ix_companies_telegram_link_code"))
    upgrade_database(engine)  # must not try to create the tables again
    assert _version(engine) == _head()
    with engine.connect() as conn:
        assert conn.execute(text("SELECT name FROM companies")).scalar_one() == "Kept Co"
    assert schema_differences(engine) == []  # migration 0002 added the missing index
    assert BASELINE == ScriptDirectory.from_config(alembic_config()).get_base()
