"""driver checklist, date of birth, assigned truck, termination; truck permits

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DRIVER_DATES = ("date_of_birth", "termination_date", "clearinghouse_date", "mvr_date")
DRIVER_CHECKLIST = ("paperwork_status", "drug_test_status", "clearinghouse_status", "mvr_status")


def upgrade() -> None:
    with op.batch_alter_table("drivers", schema=None) as batch_op:
        for name in DRIVER_DATES:
            batch_op.add_column(sa.Column(name, sa.Date(), nullable=True))
        for name in DRIVER_CHECKLIST:
            batch_op.add_column(sa.Column(name, sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column("truck_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key("fk_drivers_truck_id_trucks", "trucks", ["truck_id"], ["id"], ondelete="SET NULL")
        batch_op.create_index(batch_op.f("ix_drivers_truck_id"), ["truck_id"], unique=False)

    op.create_table(
        "truck_permits",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("truck_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=30), nullable=False),
        sa.Column("number", sa.String(length=60), nullable=True),
        sa.Column("expiry", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(["truck_id"], ["trucks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("truck_id", "kind"),
    )
    with op.batch_alter_table("truck_permits", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_truck_permits_truck_id"), ["truck_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("truck_permits", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_truck_permits_truck_id"))
    op.drop_table("truck_permits")

    with op.batch_alter_table("drivers", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_drivers_truck_id"))
        batch_op.drop_constraint("fk_drivers_truck_id_trucks", type_="foreignkey")
        batch_op.drop_column("truck_id")
        for name in DRIVER_CHECKLIST + DRIVER_DATES:
            batch_op.drop_column(name)
