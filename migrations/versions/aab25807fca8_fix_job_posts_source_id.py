"""remove generated sequence from job_posts.source_id

Revision ID: aab25807fca8
Revises: 5012a36d1bca
Create Date: 2026-12-16 12:57:43.248472

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'aab25807fca8'
down_revision: Union[str, Sequence[str], None] = '5012a36d1bca'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Use only caller-supplied source IDs; the source ID is not generated locally."""
    # Alembic's autogenerate sees the SERIAL-owned sequence and omits it, so
    # remove the reflected default and its sequence explicitly.
    op.execute("ALTER TABLE job_posts ALTER COLUMN source_id DROP DEFAULT")
    op.execute("DROP SEQUENCE job_posts_source_id_seq")


def downgrade() -> None:
    """Restore the SERIAL-like source ID default."""
    op.execute("CREATE SEQUENCE job_posts_source_id_seq")
    op.execute("ALTER SEQUENCE job_posts_source_id_seq OWNED BY job_posts.source_id")
    op.execute(
        "SELECT setval('job_posts_source_id_seq', "
        "COALESCE(MAX(source_id), 1), MAX(source_id) IS NOT NULL) FROM job_posts"
    )
    op.execute(
        "ALTER TABLE job_posts ALTER COLUMN source_id "
        "SET DEFAULT nextval('job_posts_source_id_seq'::regclass)"
    )
