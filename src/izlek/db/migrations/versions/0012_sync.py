"""Portable list/tag identities and the state of an optional sync server."""

from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision = "0012_sync"
down_revision = "0011_episode_ratings_favorites"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    for name in ("custom_list", "tag"):
        # Added without a table rebuild: dropping the old table would cascade
        # into the memberships that reference it.
        op.add_column(name, sa.Column("sync_id", sa.String(length=36)))
        table = sa.table(name, sa.column("id"), sa.column("sync_id"))
        for row_id in connection.scalars(sa.select(table.c.id)).all():
            connection.execute(
                table.update()
                .where(table.c.id == row_id)
                .values(sync_id=str(uuid4()))
            )
        op.create_index(f"ix_{name}_sync_id", name, ["sync_id"], unique=True)
    op.create_table(
        "sync_base",
        sa.Column("key", sa.String(length=160), primary_key=True),
        sa.Column("value", sa.JSON(none_as_null=True)),
        sa.Column("version", sa.Integer(), nullable=False),
    )
    op.create_table(
        "sync_pending",
        sa.Column("key", sa.String(length=160), primary_key=True),
        sa.Column("value", sa.JSON(none_as_null=True)),
    )
    op.create_table(
        "sync_conflict",
        sa.Column("key", sa.String(length=160), primary_key=True),
        sa.Column("field", sa.String(length=40), primary_key=True),
    )
    op.create_table(
        "sync_state",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("library_id", sa.String(length=64)),
        sa.Column("cursor", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_success_at", sa.DateTime()),
    )


def downgrade() -> None:
    for name in ("sync_state", "sync_conflict", "sync_pending", "sync_base"):
        op.drop_table(name)
    for name in ("tag", "custom_list"):
        op.drop_index(f"ix_{name}_sync_id", table_name=name)
        op.drop_column(name, "sync_id")
