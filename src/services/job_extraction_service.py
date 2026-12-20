import logging

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from src.client.ai_model_invoke import complete
from src.models.dto.response_model import (
    JobExtraction,
    JobPostData,
    JobPostListData,
    Pagination,
)
from src.repository.job_post_repository import JobPostRepository
from src.repository.schema.schema import JobPostStatus
from src.utils.prompts.job_extraction_prompt import (
    JOB_EXTRACTION_SYSTEM_PROMPT,
    build_extraction_user_prompt,
)
from src.utils.exceptions.custom_exceptions import (
    AppError,
    ExtractionError,
    JobPostNotFoundError,
    ServiceError,
)
from src.utils.exceptions.error_codes import ErrorCode
from src.utils.json_parser import parse_extraction_json

logger = logging.getLogger(__name__)


async def extract_job(title: str, text: str) -> JobExtraction:
    """Extract and validate a post, retrying once with correction context."""
    initial_prompt = build_extraction_user_prompt(title, text)
    previous_reply: str | None = None
    previous_error: Exception | None = None

    for attempt in range(2):
        user_prompt = initial_prompt
        if previous_reply is not None and previous_error is not None:
            user_prompt += (
                "\n\n<correction>\n"
                f"Your previous reply was invalid: {previous_error}.\n"
                "Previous reply:\n"
                f"{previous_reply}\n"
                "Return a corrected response containing only the JSON object.\n"
                "</correction>"
            )

        raw_reply = await complete(
            JOB_EXTRACTION_SYSTEM_PROMPT,
            user_prompt,
            max_tokens=600,
            temperature=0,
        )
        try:
            parsed = parse_extraction_json(raw_reply)
            return JobExtraction.model_validate(parsed)
        except (ValueError, ValidationError) as exc:
            previous_reply = raw_reply
            previous_error = exc
            logger.warning("Job extraction response was invalid on attempt %d: %s", attempt + 1, exc)

    raise ExtractionError(
        ErrorCode.EXTRACTION_FAILED,
        "The model returned invalid job extraction data after one retry",
    ) from previous_error


async def list_job_posts(
    session: AsyncSession,
    status: JobPostStatus | None,
    limit: int,
    offset: int,
) -> JobPostListData:
    try:
        jobs, total = await JobPostRepository(session).list_jobs(
            status=status,
            limit=limit,
            offset=offset,
        )
        return JobPostListData(
            jobs=[JobPostData.model_validate(job) for job in jobs],
            pagination=Pagination(total_count=total, skip=offset, limit=limit),
        )
    except Exception as exc:
        if isinstance(exc, AppError):
            raise
        raise ServiceError(ErrorCode.INTERNAL_ERROR, "Failed to list job posts") from exc


async def get_job_post(session: AsyncSession, source_id: int, source: str = "jobviareferral") -> JobPostData:
    try:
        job = await JobPostRepository(session).get_by_id(source_id, source)
        if job is None:
            raise JobPostNotFoundError(
                ErrorCode.JOB_POST_NOT_FOUND,
                f"No job post with source id {source_id}",
            )
        return JobPostData.model_validate(job)
    except Exception as exc:
        if isinstance(exc, AppError):
            raise
        raise ServiceError(ErrorCode.INTERNAL_ERROR, "Failed to retrieve job post") from exc
