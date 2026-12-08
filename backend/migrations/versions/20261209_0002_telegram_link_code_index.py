"""index on companies.telegram_link_code, if missing

Databases made before migrations got this column from the old startup code, which added
columns but not their indexes. New databases already have the index from the baseline.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

INDEX = "ix_companies_telegram_link_code"


def _has_index() -> bool:
    return any(i["name"] == INDEX for i in sa.inspect(op.get_bind()).get_indexes("companies"))


def upgrade() -> None:
    if not _has_index():
        op.create_index(INDEX, "companies", ["telegram_link_code"])


def downgrade() -> None:
    pass  # the index belongs to the baseline; nothing to undo
