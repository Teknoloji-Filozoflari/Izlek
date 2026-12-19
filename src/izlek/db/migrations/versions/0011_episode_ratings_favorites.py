"""TMDb episode ratings and local favourite episodes."""

import sqlalchemy as sa
from alembic import op

revision = "0011_episode_ratings_favorites"
down_revision = "0010_followed_people"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("episode") as batch:
        batch.add_column(sa.Column("vote_average", sa.Float()))
        batch.add_column(sa.Column("vote_count", sa.Integer()))
    with op.batch_alter_table("episode_progress") as batch:
        batch.add_column(
            sa.Column(
                "favorite",
                sa.Boolean(),
                server_default=sa.text("0"),
                nullable=False,
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("episode_progress") as batch:
        batch.drop_column("favorite")
    with op.batch_alter_table("episode") as batch:
        batch.drop_column("vote_count")
        batch.drop_column("vote_average")
