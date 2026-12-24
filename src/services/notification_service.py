import logging
from urllib.parse import urlparse

from sqlalchemy.ext.asyncio import AsyncSession

from src.client.telegram_client import TelegramBotClient
from src.models.dto.response_model import NotificationSummary
from src.repository.job_post_repository import JobPostRepository
from src.utils.exceptions.custom_exceptions import NotificationError
from src.utils.exceptions.error_codes import ErrorCode
from src.utils.job_fingerprint import application_fingerprint

logger = logging.getLogger(__name__)

_SOCIAL_HOSTS = ("whatsapp.com", "wa.me", "telegram.me", "t.me", "instagram.com", "facebook.com", "linkedin.com", "twitter.com", "x.com")


def _is_application_url(value: str) -> bool:
    try:
        url = urlparse(value)
        host = (url.hostname or "").lower()
        return url.scheme in {"http", "https"} and bool(host) and not any(
            host == social or host.endswith("." + social) for social in _SOCIAL_HOSTS
        )
    except ValueError:
        return False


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

    candidates = [extraction.get("apply_link"), *(extraction.get("apply_links") or [])]
    apply_links = list(dict.fromkeys(url for url in candidates if isinstance(url, str) and _is_application_url(url)))

    message = (
        f"Role: {title}\nCompany: {company}\nLocation: {location_text}\nExperience: {experience_text}\n"
        f"Job post: {job.link}"
    )
    if apply_links:
        message += f"\nApply: {apply_links[0]}"
    elif not extraction.get("apply_emails"):
        message += f"\nApply: {job.link}"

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
    sent_fingerprints: set[str] = set()
    for job in pending:
        fingerprint = getattr(job, "application_fingerprint", None) or application_fingerprint(job.extraction)
        if fingerprint and (
            fingerprint in sent_fingerprints or await repository.has_notified_application(fingerprint)
        ):
            await repository.suppress_notification(job.source_id, job.source)
            continue
        try:
            await client.send_message(_format_job_alert(job))
            await repository.mark_notified(job.source_id, job.source)
            sent += 1
            if fingerprint:
                sent_fingerprints.add(fingerprint)
        except NotificationError as exc:
            logger.error("Telegram alert failed for job %s: %s", job.source_id, exc)
            raise NotificationError(
                ErrorCode.TELEGRAM_SEND_FAILED,
                f"Telegram alert failed for job {job.source_id}; successful earlier alerts were marked sent",
            ) from exc

    return NotificationSummary(pending=len(pending), sent=sent)
