"""People the user follows, with their saved filmography."""

import sqlalchemy as sa
from alembic import op

revision = "0009_followed_people"
down_revision = "0008_episode_freshness"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "followed_person",
        sa.Column("tmdb_id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("name", sa.String(length=300), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("profile_path", sa.String(length=500)),
        sa.Column("credits", sa.JSON()),
        sa.Column("credits_synced_at", sa.DateTime()),
        sa.Column(
            "followed_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint(
            "role IN ('actor', 'director')", name="ck_followed_person_role"
        ),
    )


def downgrade() -> None:
    op.drop_table("followed_person")
