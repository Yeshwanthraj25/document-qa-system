import logging

from sqlalchemy.ext.asyncio import AsyncSession

from src.client.telegram_client import TelegramBotClient
from src.models.dto.response_model import NotificationSummary
from src.repository.job_post_repository import JobPostRepository
from src.utils.exceptions.custom_exceptions import NotificationError
from src.utils.exceptions.error_codes import ErrorCode

logger = logging.getLogger(__name__)


def _format_job_alert(job) -> str:
    extraction = job.extraction or {}
    title = extraction.get("role_title") or job.title
    company = extraction.get("company") or "Company not stated"
    locations = extraction.get("locations") or []
    location_text = ", ".join(locations) if locations else "Location not stated"

    minimum = extraction.get("min_experience_years")
    maximum = extraction.get("max_experience_years")
    if minimum is None and maximum is None:
        experience_text = "Experience not stated"
    elif minimum is None:
        experience_text = f"Up to {maximum:g} years"
    elif maximum is None:
        experience_text = f"Minimum {minimum:g} years"
    else:
        minimum_text = "0" if minimum == 0 else f"{minimum:g}"
        experience_text = f"{minimum_text}–{maximum:g} years"

    apply_link = extraction.get("apply_link") or job.link
    apply_links = list(extraction.get("apply_links") or [])
    if extraction.get("apply_link") and extraction["apply_link"] not in apply_links:
        apply_links.insert(0, extraction["apply_link"])

    message = (
        f"{title}\n{company}\n{location_text}\n{experience_text}\n"
        f"Job post: {job.link}"
    )
    if apply_links:
        message += "\nApplication links:\n" + "\n".join(f"- {url}" for url in apply_links)
    else:
        message += f"\nApply: {apply_link}"

    apply_emails = extraction.get("apply_emails") or []
    if apply_emails:
        message += "\nEmail: " + ", ".join(apply_emails)
    application_note = extraction.get("application_note")
    if application_note:
        message += f"\nApplication note: {application_note}"
    return message


async def send_pending_job_alerts(session: AsyncSession) -> NotificationSummary:
    repository = JobPostRepository(session)
    pending = await repository.list_pending_notification()
    client = TelegramBotClient()

    sent = 0
    for job in pending:
        try:
            await client.send_message(_format_job_alert(job))
            await repository.mark_notified(job.source_id, job.source)
            sent += 1
        except NotificationError as exc:
            logger.error("Telegram alert failed for job %s: %s", job.source_id, exc)
            raise NotificationError(
                ErrorCode.TELEGRAM_SEND_FAILED,
                f"Telegram alert failed for job {job.source_id}; successful earlier alerts were marked sent",
            ) from exc

    return NotificationSummary(pending=len(pending), sent=sent)
