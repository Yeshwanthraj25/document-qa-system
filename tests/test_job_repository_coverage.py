from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.exc import SQLAlchemyError

from src.models.dto.input_dto import RawJob
from src.models.dto.response_model import JobExtraction, RuleDecision
from src.repository.job_post_repository import JobPostRepository
from src.utils.exceptions.custom_exceptions import RepositoryError


@pytest.fixture
def session():
    return MagicMock(execute=AsyncMock(return_value=MagicMock()), scalar=AsyncMock(return_value=None), commit=AsyncMock(), rollback=AsyncMock())


@pytest.fixture
def job():
    return RawJob(id=1, source="example", title="Python developer", link="https://example.com/1", posted_at=datetime.now(timezone.utc), text="Chennai")


@pytest.mark.asyncio
async def test_insert_existing_and_empty_batches(session, job):
    repo = JobPostRepository(session)
    assert await repo.insert_new([]) == set()
    assert await repo.existing_ids([]) == set()
    session.execute.assert_not_awaited()
    session.execute.return_value.tuples.return_value.all.return_value = [("example", 1)]
    assert await repo.insert_new([job, job]) == {("example", 1)}
    session.commit.assert_awaited_once()
    assert await repo.existing_ids([job]) == {("example", 1)}


@pytest.mark.asyncio
async def test_save_and_notification_paths(session):
    repo = JobPostRepository(session)
    session.execute.return_value.rowcount = 1
    extraction = JobExtraction(company="Example", role_title="Python developer")
    decision = RuleDecision(passed=True, reasons=[], flags=[])
    await repo.save_result(1, "matched", extraction, decision, source="example")
    await repo.save_result(1, "matched", source="example")
    session.execute.return_value.scalar_one_or_none.return_value = 1
    await repo.mark_notified(1, "example")
    await repo.suppress_notification(1, "example")
    session.execute.return_value.first.return_value = (1,)
    assert await repo.has_notified_application("abc") is True
    session.execute.return_value.first.return_value = None
    assert await repo.has_notified_application("abc") is False


@pytest.mark.asyncio
async def test_missing_and_already_notified(session):
    repo = JobPostRepository(session)
    session.execute.return_value.rowcount = 0
    with pytest.raises(RepositoryError):
        await repo.save_result(2, "new", source="example")
    session.execute.return_value.scalar_one_or_none.return_value = None
    session.scalar.return_value = 1
    await repo.mark_notified(1, "example")
    session.scalar.return_value = None
    with pytest.raises(RepositoryError):
        await repo.mark_notified(2, "example")
    assert session.rollback.await_count == 3


@pytest.mark.asyncio
async def test_list_and_get(session):
    repo = JobPostRepository(session)
    row = object()
    session.execute.return_value.scalars.return_value.all.return_value = [row]
    assert await repo.list_pending_notification() == [row]
    assert await repo.list_by_statuses([]) == []
    assert await repo.list_by_statuses(["new"]) == [row]
    session.execute.return_value.scalar_one_or_none.return_value = row
    assert await repo.get_by_id(1, "example") is row
    session.scalar.return_value = 1
    assert await repo.list_jobs("matched", 10, 0) == ([row], 1)
    session.scalar.return_value = None
    assert await repo.list_jobs() == ([row], 0)


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["insert", "existing", "save", "pending", "statuses", "get", "notify", "fingerprint", "suppress", "list"])
async def test_database_errors_roll_back(session, job, operation):
    repo = JobPostRepository(session)
    session.execute.side_effect = SQLAlchemyError("database unavailable")
    operations = {
        "insert": lambda: repo.insert_new([job]), "existing": lambda: repo.existing_ids([job]),
        "save": lambda: repo.save_result(1, "new", source="example"), "pending": repo.list_pending_notification,
        "statuses": lambda: repo.list_by_statuses(["new"]), "get": lambda: repo.get_by_id(1),
        "notify": lambda: repo.mark_notified(1), "fingerprint": lambda: repo.has_notified_application("abc"),
        "suppress": lambda: repo.suppress_notification(1, "example"), "list": repo.list_jobs,
    }
    with pytest.raises(RepositoryError):
        await operations[operation]()
    session.rollback.assert_awaited_once()
