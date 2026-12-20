import logging
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from src.client.job_client import JobSourceClient
from src.client.fresheroffcampus_client import FresherOffCampusClient
from src.client.freshersvoice_client import FreshersVoiceClient
from src.client.findmyjobss_client import FindMyJobssClient
from src.models.dto.response_model import JobScrapeSummary, RuleDecision
from src.repository.job_post_repository import JobPostRepository
from src.repository.schema.schema import JobPostStatus
from src.settings import settings
from src.services.job_extraction_service import extract_job
from src.utils.exceptions.custom_exceptions import (
    AppError,
    ClientError,
    ExtractionError,
    JobSourceError,
    ServiceError,
)
from src.utils.exceptions.error_codes import ErrorCode
from src.utils.job_filter import stage1_title_filter
from src.utils.job_rules import evaluate_job

logger = logging.getLogger(__name__)


async def _process_job(job, repository: JobPostRepository) -> JobPostStatus:
    source_id = getattr(job, "id", None)
    if source_id is None:
        source_id = job.source_id
    source_name = getattr(job, "source", "jobviareferral")

    title_result = stage1_title_filter(job.title)
    if not title_result.passed:
        decision = RuleDecision(
            passed=False,
            reasons=[title_result.reason],
            flags=[],
        )
        await repository.save_result(
            source_id,
            JobPostStatus.REJECTED_TITLE,
            source=source_name,
            decision=decision,
        )
        return JobPostStatus.REJECTED_TITLE

    try:
        extraction = await extract_job(job.title, job.text)
    except (ExtractionError, ClientError) as exc:
        logger.warning("Job extraction failed for source id %s: %s", source_id, exc)
        await repository.save_result(source_id, JobPostStatus.EXTRACTION_FAILED, source=source_name)
        return JobPostStatus.EXTRACTION_FAILED

    decision = evaluate_job(
        extraction,
        target_cities=list(settings.TARGET_CITIES),
        graduation_year=settings.GRADUATION_YEAR,
        max_min_experience=settings.MAX_ALLOWED_MIN_EXPERIENCE,
    )
    status = JobPostStatus.MATCHED if decision.passed else JobPostStatus.REJECTED_RULES
    await repository.save_result(source_id, status, extraction, decision, source=source_name)
    return status


async def scrape_jobs(
    session: AsyncSession,
    max_pages: int | None = None,
    after: datetime | None = None,
) -> JobScrapeSummary:
    """Retry recent unfinished rows, then scrape and process new posts."""
    repository = JobPostRepository(session)
    counts = {
        JobPostStatus.REJECTED_TITLE: 0,
        JobPostStatus.EXTRACTION_FAILED: 0,
        JobPostStatus.MATCHED: 0,
        JobPostStatus.REJECTED_RULES: 0,
    }
    pending_reprocessed = 0
    pages_fetched = 0
    posts_seen = 0
    inserted_count = 0
    duplicate_count = 0
    stopped_at_existing = False

    try:
        pending = await repository.list_by_statuses(
            [JobPostStatus.NEW, JobPostStatus.EXTRACTION_FAILED],
            limit=100,
        )
        for job in pending:
            status = await _process_job(job, repository)
            counts[status] += 1
            pending_reprocessed += 1

        sources = [JobSourceClient(), FresherOffCampusClient(), FreshersVoiceClient(), FindMyJobssClient()]
        for source in sources:
            stopped_for_source = False
            seen_page_keys: set[tuple[str, int]] = set()
            async for page in source.iter_pages(after=after, max_pages=max_pages):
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
                        if isinstance(source, FreshersVoiceClient) or not getattr(source, "stop_at_existing", True):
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
                    status = await _process_job(job, repository)
                    counts[status] += 1
                if stopped_for_source:
                    break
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
        rejected_title=counts[JobPostStatus.REJECTED_TITLE],
        extraction_failed=counts[JobPostStatus.EXTRACTION_FAILED],
        matched=counts[JobPostStatus.MATCHED],
        rejected_rules=counts[JobPostStatus.REJECTED_RULES],
        stopped_at_existing=stopped_at_existing,
    )
