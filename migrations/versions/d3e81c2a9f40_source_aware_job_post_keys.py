"""Make job post identifiers source-aware.

Revision ID: d3e81c2a9f40
Revises: aab25807fca8
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "d3e81c2a9f40"
down_revision: Union[str, Sequence[str], None] = "aab25807fca8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column("job_posts", "source_id", type_=sa.BigInteger(), existing_type=sa.Integer(), existing_nullable=False)
    op.add_column(
        "job_posts",
        sa.Column("source", sa.String(length=64), nullable=False, server_default="jobviareferral"),
    )
    op.drop_constraint("job_posts_pkey", "job_posts", type_="primary")
    op.create_primary_key("job_posts_pkey", "job_posts", ["source", "source_id"])


def downgrade() -> None:
    duplicates = op.get_bind().execute(sa.text(
        "SELECT source_id FROM job_posts GROUP BY source_id HAVING COUNT(*) > 1 LIMIT 1"
    )).first()
    if duplicates:
        raise RuntimeError("Cannot downgrade while source IDs overlap across sources")
    out_of_range = op.get_bind().execute(sa.text(
        "SELECT source_id FROM job_posts WHERE source_id > 2147483647 OR source_id < -2147483648 LIMIT 1"
    )).first()
    if out_of_range:
        raise RuntimeError("Cannot downgrade while source IDs exceed the integer range")
    op.drop_constraint("job_posts_pkey", "job_posts", type_="primary")
    op.create_primary_key("job_posts_pkey", "job_posts", ["source_id"])
    op.drop_column("job_posts", "source")
    op.alter_column("job_posts", "source_id", type_=sa.Integer(), existing_type=sa.BigInteger(), existing_nullable=False)
