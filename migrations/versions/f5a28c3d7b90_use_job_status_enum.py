"""Use a PostgreSQL enum for job post status."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "f5a28c3d7b90"
down_revision = "e4f19b2c6a71"
branch_labels = None
depends_on = None

STATUS_VALUES = ("new", "rejected_title", "extraction_failed", "rejected_rules", "matched")
status_enum = postgresql.ENUM(*STATUS_VALUES, name="job_post_status", create_type=False)


def upgrade() -> None:
    status_enum.create(op.get_bind(), checkfirst=True)
    op.alter_column("job_posts", "status", server_default=None, existing_type=sa.String(32))
    op.drop_constraint("ck_job_posts_status", "job_posts", type_="check")
    op.alter_column(
        "job_posts", "status", type_=status_enum, existing_type=sa.String(32),
        postgresql_using="status::job_post_status",
    )
    op.alter_column("job_posts", "status", server_default=sa.text("'new'::job_post_status"))


def downgrade() -> None:
    op.alter_column("job_posts", "status", server_default=None, existing_type=status_enum)
    op.alter_column(
        "job_posts", "status", type_=sa.String(32), existing_type=status_enum,
        postgresql_using="status::text",
    )
    values = ", ".join(f"'{value}'" for value in STATUS_VALUES)
    op.create_check_constraint("ck_job_posts_status", "job_posts", f"status IN ({values})")
    op.alter_column("job_posts", "status", server_default=sa.text("'new'"))
    status_enum.drop(op.get_bind(), checkfirst=True)
