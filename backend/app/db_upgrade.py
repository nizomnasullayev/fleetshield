"""Add new columns to existing tables at startup.

`Base.metadata.create_all` creates missing tables but never changes existing ones, so a
column added to a model (e.g. the driver's address) would be missing in a database created
earlier. Until we switch to Alembic migrations, this adds such columns (nullable only).
"""

import logging

from sqlalchemy import Engine, inspect, text

from .database import Base

log = logging.getLogger("fleetshield")


def add_missing_columns(engine: Engine) -> None:
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue
            have = {c["name"] for c in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name in have:
                    continue
                if not column.nullable:
                    log.warning("Column %s.%s is missing and NOT NULL; add it by hand", table.name, column.name)
                    continue
                col_type = column.type.compile(dialect=engine.dialect)
                conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {col_type}'))
                log.info("Database: added column %s.%s", table.name, column.name)


def move_old_reminder_records(engine: Engine) -> None:
    """Reminders used to be email-only, recorded in "reminders_sent". They now live in
    "reminder_deliveries" with a channel. Copy the old rows over once, then drop the old table."""
    if "reminders_sent" not in inspect(engine).get_table_names():
        return
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO reminder_deliveries (company_id, channel, kind, entity_id, item, due_date, step, sent_at) "
            "SELECT company_id, 'email', kind, entity_id, item, due_date, step, sent_at FROM reminders_sent"
        ))
        conn.execute(text("DROP TABLE reminders_sent"))
    log.info("Database: moved email reminder records to reminder_deliveries")
