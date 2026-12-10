import os


# Service modules construct their SQLAlchemy engine during import. Unit tests
# use mocked database operations, so provide a harmless URL when none is set.
os.environ.setdefault(
    "DB_URL", "postgresql+asyncpg://test:test@localhost:5432/document_qa_test"
)
