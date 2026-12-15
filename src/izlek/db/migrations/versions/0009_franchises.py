"""Cache for TMDb lookups and the universe flag on custom lists."""

import sqlalchemy as sa
from alembic import op

revision = "0009_franchises"
down_revision = "0008_episode_freshness"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tmdb_cache",
        sa.Column("key", sa.String(length=160), primary_key=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(), nullable=False),
    )
    with op.batch_alter_table("custom_list") as batch:
        batch.add_column(
            sa.Column(
                "is_universe",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("0"),
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("custom_list") as batch:
        batch.drop_column("is_universe")
    op.drop_table("tmdb_cache")
