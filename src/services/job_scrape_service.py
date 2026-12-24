import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.models.dto.response_model import JobScrapeSummary, RuleDecision
from src.repository.job_post_repository import JobPostRepository
from src.settings import settings
from src.services.job_extraction_service import extract_job
from src.utils.exceptions.custom_exceptions import AppError, ClientError, ExtractionError, JobSourceError, ServiceError
from src.utils.exceptions.error_codes import ErrorCode
from src.utils.job_filter import stage1_title_filter
from src.utils.job_rules import evaluate_job

logger = logging.getLogger(__name__)


async def _process_job(job, repository: JobPostRepository, llm_limit: asyncio.Semaphore) -> str:
    source_id = getattr(job, "id", None)
    if source_id is None:
        source_id = job.source_id
    source_name = getattr(job, "source")

    title_result = stage1_title_filter(job.title)
    if not title_result.passed:
        decision = RuleDecision(
            passed=False,
            reasons=[title_result.reason],
            flags=[],
        )
        await repository.save_result(
            source_id,
            'rejected_title',
            source=source_name,
            decision=decision,
        )
        return 'rejected_title'

    try:
        async with llm_limit:
            extraction = await extract_job(job.title, job.text)
    except (ExtractionError, ClientError) as exc:
        logger.warning("Job extraction failed for source id %s: %s", source_id, exc)
        await repository.save_result(source_id, 'extraction_failed', source=source_name)
        return 'extraction_failed'

    decision = evaluate_job(
        extraction,
        target_cities=list(settings.TARGET_CITIES),
        graduation_year=settings.GRADUATION_YEAR,
        max_min_experience=settings.MAX_ALLOWED_MIN_EXPERIENCE,
    )
    status = 'matched' if decision.passed else 'rejected_rules'
    await repository.save_result(source_id, status, extraction, decision, source=source_name)
    return status


async def _scrape_source(source, session_factory, llm_limit: asyncio.Semaphore, max_pages: int | None) -> dict:
    counts = {"rejected_title": 0, "extraction_failed": 0, "matched": 0, "rejected_rules": 0}
    pages_fetched = posts_seen = inserted_count = duplicate_count = 0
    stopped_at_existing = False
    async with session_factory() as session:
        repository = JobPostRepository(session)
        stopped_for_source = False
        seen_page_keys: set[tuple[str, int]] = set()
        async for page in source.iter_pages(max_pages=max_pages):
            pages_fetched += 1
            unique_page = []
            for job in page:
                key = (job.source, job.id)
                if key not in seen_page_keys:
                    seen_page_keys.add(key)
                    unique_page.append(job)
            posts_seen += len(unique_page)
            already_stored = await repository.existing_ids(unique_page)
            duplicate_count += len(already_stored)

            fresh_page: list = []
            for job in unique_page:
                key = (job.source, job.id)
                if key in already_stored:
                    # City tables can be edited or reordered at any time.
                    if not getattr(source, "stop_at_existing", True):
                        continue
                    stopped_for_source = True
                    stopped_at_existing = True
                    break
                fresh_page.append(job)

            inserted_keys = await repository.insert_new(fresh_page)
            inserted_count += len(inserted_keys)
            duplicate_count += len(fresh_page) - len(inserted_keys)
            for job in fresh_page:
                if (job.source, job.id) not in inserted_keys:
                    continue
                status = await _process_job(job, repository, llm_limit)
                counts[status] += 1
            if stopped_for_source:
                break

    return dict(counts=counts, pages_fetched=pages_fetched, posts_seen=posts_seen, inserted_count=inserted_count, duplicate_count=duplicate_count, stopped_at_existing=stopped_at_existing)


async def scrape_jobs(session: AsyncSession, max_pages: int | None = None) -> JobScrapeSummary:
    """Retry unfinished rows, then scrape sources concurrently using separate sessions."""
    repository = JobPostRepository(session)
    counts = {"rejected_title": 0, "extraction_failed": 0, "matched": 0, "rejected_rules": 0}
    pending_reprocessed = 0
    llm_limit = asyncio.Semaphore(max(1, settings.JOBS_LLM_CONCURRENCY))
    try:
        pending = await repository.list_by_statuses(["new", "extraction_failed"], limit=100)
        for job in pending:
            status = await _process_job(job, repository, llm_limit)
            counts[status] += 1
            pending_reprocessed += 1

        sources = settings.get_job_sources()
        session_factory = async_sessionmaker(bind=session.bind, expire_on_commit=False)
        results = await asyncio.gather(
            *(_scrape_source(source, session_factory, llm_limit, max_pages) for source in sources),
            return_exceptions=True,
        )
        for result in results:
            if isinstance(result, BaseException):
                raise result
            for status, count in result["counts"].items():
                counts[status] += count
        pages_fetched = sum(r["pages_fetched"] for r in results)
        posts_seen = sum(r["posts_seen"] for r in results)
        inserted_count = sum(r["inserted_count"] for r in results)
        duplicate_count = sum(r["duplicate_count"] for r in results)
        stopped_at_existing = any(r["stopped_at_existing"] for r in results)
    except JobSourceError as exc:
        raise ServiceError(ErrorCode.JOB_SOURCE_FAILED, str(exc)) from exc
    except AppError:
        raise
    except Exception as exc:
        raise ServiceError(ErrorCode.INTERNAL_ERROR, "Failed to scrape and process jobs") from exc

    return JobScrapeSummary(
        pages_fetched=pages_fetched,
        posts_seen=posts_seen,
        inserted=inserted_count,
        duplicates=duplicate_count,
        pending_reprocessed=pending_reprocessed,
        rejected_title=counts['rejected_title'],
        extraction_failed=counts['extraction_failed'],
        matched=counts['matched'],
        rejected_rules=counts['rejected_rules'],
        stopped_at_existing=stopped_at_existing,
    )
