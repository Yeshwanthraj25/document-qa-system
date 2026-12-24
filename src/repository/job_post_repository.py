from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.dto.input_dto import RawJob
from src.models.dto.response_model import JobExtraction, RuleDecision
from src.repository.schema.schema import JobPost
from src.utils.job_fingerprint import application_fingerprint
from src.utils.exceptions.custom_exceptions import RepositoryError
from src.utils.exceptions.error_codes import ErrorCode


class JobPostRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def insert_new(self, jobs: list[RawJob]) -> set[tuple[str, int]]:
        if not jobs:
            return set()

        statement = (
            insert(JobPost)
            .values(
                [
                    {
                        "source_id": job.id,
                        "source": job.source,
                        "title": job.title,
                        "link": job.link,
                        "posted_at": job.posted_at,
                        "text": job.text,
                    }
                    for job in jobs
                ]
            )
            .on_conflict_do_nothing(index_elements=[JobPost.source, JobPost.source_id])
            .returning(JobPost.source, JobPost.source_id)
        )
        try:
            inserted_ids = set((await self.session.execute(statement)).tuples().all())
            await self.session.commit()
            return inserted_ids
        except SQLAlchemyError as exc:
            await self.session.rollback()
            raise RepositoryError(ErrorCode.DATABASE_ERROR, "Failed to insert job posts") from exc

    async def existing_ids(self, jobs: list[RawJob]) -> set[tuple[str, int]]:
        if not jobs:
            return set()

        keys = [(job.source, job.id) for job in jobs]
        statement = select(JobPost.source, JobPost.source_id).where(
            or_(*[and_(JobPost.source == source, JobPost.source_id == source_id) for source, source_id in keys])
        )
        try:
            return set((await self.session.execute(statement)).tuples().all())
        except SQLAlchemyError as exc:
            await self.session.rollback()
            raise RepositoryError(ErrorCode.DATABASE_ERROR, "Failed to find existing job posts") from exc

    async def save_result(
        self,
        source_id: int,
        status: str,
        extraction: JobExtraction | None = None,
        decision: RuleDecision | None = None,
        *,
        source: str,
    ) -> None:
        """Save the status and supplied payloads; omitted payloads remain unchanged."""
        values = {"status": status}
        if extraction is not None:
            values["extraction"] = extraction.model_dump(mode="json")
            values["application_fingerprint"] = application_fingerprint(values["extraction"])
        if decision is not None:
            values["decision"] = decision.model_dump(mode="json")
        statement = update(JobPost).where(JobPost.source == source, JobPost.source_id == source_id).values(**values)
        try:
            result = await self.session.execute(statement)
            if result.rowcount == 0:
                await self.session.rollback()
                raise RepositoryError(
                    ErrorCode.DATABASE_ERROR,
                    f"Cannot save processing result for missing job {source_id}",
                )
            await self.session.commit()
        except SQLAlchemyError as exc:
            await self.session.rollback()
            raise RepositoryError(ErrorCode.DATABASE_ERROR, "Failed to save job processing result") from exc

    async def list_pending_notification(self) -> list[JobPost]:
        statement = (
            select(JobPost)
            .where(
                JobPost.status == 'matched',
                JobPost.notified_at.is_(None),
                JobPost.notification_suppressed_at.is_(None),
            )
            .order_by(JobPost.posted_at.asc(), JobPost.source_id.asc())
        )
        try:
            return list((await self.session.execute(statement)).scalars().all())
        except SQLAlchemyError as exc:
            await self.session.rollback()
            raise RepositoryError(
                ErrorCode.DATABASE_ERROR, "Failed to list jobs pending notification"
            ) from exc

    async def list_by_statuses(
        self,
        statuses: list[str],
        limit: int = 100,
        since: datetime | None = None,
    ) -> list[JobPost]:
        if not statuses:
            return []

        if since is None:
            since = datetime.now(timezone.utc) - timedelta(days=3)

        statement = (
            select(JobPost)
            .where(
                JobPost.status.in_([status for status in statuses]),
                JobPost.scraped_at >= since,
            )
            .order_by(
                JobPost.scraped_at.desc(),
                JobPost.posted_at.desc(),
                JobPost.source_id.desc(),
            )
            .limit(limit)
        )
        try:
            return list((await self.session.execute(statement)).scalars().all())
        except SQLAlchemyError as exc:
            await self.session.rollback()
            raise RepositoryError(ErrorCode.DATABASE_ERROR, "Failed to list jobs by status") from exc

    async def get_by_id(self, source_id: int, source: str = "jobviareferral") -> JobPost | None:
        statement = select(JobPost).where(JobPost.source == source, JobPost.source_id == source_id)
        try:
            return (await self.session.execute(statement)).scalar_one_or_none()
        except SQLAlchemyError as exc:
            await self.session.rollback()
            raise RepositoryError(ErrorCode.DATABASE_ERROR, "Failed to get job post") from exc

    async def mark_notified(self, source_id: int, source: str = "jobviareferral") -> None:
        statement = (
            update(JobPost)
            .where(JobPost.source == source, JobPost.source_id == source_id, JobPost.notified_at.is_(None))
            .values(notified_at=func.now())
            .returning(JobPost.source_id)
        )
        try:
            updated_id = (await self.session.execute(statement)).scalar_one_or_none()
            if updated_id is None:
                exists = await self.session.scalar(
                    select(JobPost.source_id).where(JobPost.source == source, JobPost.source_id == source_id)
                )
                if exists is None:
                    await self.session.rollback()
                    raise RepositoryError(
                        ErrorCode.DATABASE_ERROR,
                        f"Cannot mark missing job {source_id} as notified",
                    )
                await self.session.rollback()
                return
            await self.session.commit()
        except SQLAlchemyError as exc:
            await self.session.rollback()
            raise RepositoryError(ErrorCode.DATABASE_ERROR, "Failed to mark job as notified") from exc

    async def has_notified_application(self, fingerprint: str) -> bool:
        statement = select(JobPost.source_id).where(
            JobPost.application_fingerprint == fingerprint,
            JobPost.notified_at.is_not(None),
        ).limit(1)
        try:
            return (await self.session.execute(statement)).first() is not None
        except SQLAlchemyError as exc:
            await self.session.rollback()
            raise RepositoryError(ErrorCode.DATABASE_ERROR, "Failed to check application notifications") from exc

    async def suppress_notification(self, source_id: int, source: str) -> None:
        statement = update(JobPost).where(
            JobPost.source == source,
            JobPost.source_id == source_id,
            JobPost.notified_at.is_(None),
            JobPost.notification_suppressed_at.is_(None),
        ).values(notification_suppressed_at=func.now())
        try:
            await self.session.execute(statement)
            await self.session.commit()
        except SQLAlchemyError as exc:
            await self.session.rollback()
            raise RepositoryError(ErrorCode.DATABASE_ERROR, "Failed to suppress duplicate notification") from exc

    async def list_jobs(
        self,
        status: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[JobPost], int]:
        conditions = [JobPost.status == status] if status is not None else []
        statement = (
            select(JobPost)
            .where(*conditions)
            .order_by(JobPost.posted_at.desc(), JobPost.source_id.desc())
            .offset(offset)
            .limit(limit)
        )
        try:
            jobs = list((await self.session.execute(statement)).scalars().all())
            total = await self.session.scalar(
                select(func.count()).select_from(JobPost).where(*conditions)
            )
            return jobs, total or 0
        except SQLAlchemyError as exc:
            await self.session.rollback()
            raise RepositoryError(ErrorCode.DATABASE_ERROR, "Failed to list job posts") from exc
