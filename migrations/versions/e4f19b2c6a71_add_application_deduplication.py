"""Track shared application destinations and suppressed notifications."""
from alembic import op
import sqlalchemy as sa

from src.utils.job_fingerprint import application_fingerprint

revision = "e4f19b2c6a71"
down_revision = "d3e81c2a9f40"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("job_posts", sa.Column("application_fingerprint", sa.String(64), nullable=True))
    op.add_column("job_posts", sa.Column("notification_suppressed_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_job_posts_application_fingerprint", "job_posts", ["application_fingerprint"])
    if op.get_context().as_sql:
        return
    connection = op.get_bind()
    posts = sa.table("job_posts", sa.column("source"), sa.column("source_id"),
                     sa.column("extraction", sa.JSON), sa.column("application_fingerprint"))
    for row in connection.execute(sa.select(posts.c.source, posts.c.source_id, posts.c.extraction)):
        fingerprint = application_fingerprint(row.extraction)
        if fingerprint:
            connection.execute(posts.update().where(posts.c.source == row.source,
                               posts.c.source_id == row.source_id).values(application_fingerprint=fingerprint))


def downgrade() -> None:
    op.drop_index("ix_job_posts_application_fingerprint", table_name="job_posts")
    op.drop_column("job_posts", "notification_suppressed_at")
    op.drop_column("job_posts", "application_fingerprint")
