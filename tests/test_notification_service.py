from types import SimpleNamespace

import pytest

from src.services import notification_service
from src.utils.exceptions.custom_exceptions import NotificationError
from src.utils.exceptions.error_codes import ErrorCode


def make_job(source_id):
    return SimpleNamespace(
        source="jobviareferral",
        source_id=source_id,
        title="Python Backend Developer",
        link=f"https://example.test/{source_id}",
        extraction={
            "company": "Example",
            "role_title": "Python Backend Developer",
            "locations": ["Chennai"],
            "min_experience_years": 0,
            "max_experience_years": 2,
            "apply_link": None,
        },
    )


def test_alert_labels_and_filters_social_links():
    job = make_job(10)
    job.extraction.update(
        apply_link="https://www.pepsicojobs.com/main/jobs/450745",
        apply_links=[
            "https://www.whatsapp.com/channel/example",
            "https://telegram.me/example",
            "https://www.instagram.com/example",
        ],
    )
    message = notification_service._format_job_alert(job)
    assert "Role: Python Backend Developer" in message
    assert "Company: Example" in message
    assert "Location: Chennai" in message
    assert "Experience: 0–2 years" in message
    assert "Apply: https://www.pepsicojobs.com/main/jobs/450745" in message
    assert "whatsapp.com" not in message
    assert "telegram.me" not in message
    assert "instagram.com" not in message


@pytest.mark.asyncio
async def test_duplicate_application_is_not_sent_twice(monkeypatch):
    jobs = [make_job(10), make_job(11)]
    jobs[1].source = "freshersvoice"
    for job in jobs:
        job.extraction["apply_link"] = "https://example.com/jobs/123"
    sent, suppressed, marked = [], [], []

    class FakeRepository:
        def __init__(self, session):
            pass

        async def list_pending_notification(self):
            return jobs

        async def has_notified_application(self, fingerprint):
            return False

        async def mark_notified(self, source_id, source):
            marked.append((source, source_id))

        async def suppress_notification(self, source_id, source):
            suppressed.append((source, source_id))

    class FakeClient:
        async def send_message(self, message):
            sent.append(message)

    monkeypatch.setattr(notification_service, "JobPostRepository", FakeRepository)
    monkeypatch.setattr(notification_service, "TelegramBotClient", FakeClient)
    result = await notification_service.send_pending_job_alerts(object())
    assert result.sent == len(sent) == 1
    assert marked == [("jobviareferral", 10)]
    assert suppressed == [("freshersvoice", 11)]


@pytest.mark.asyncio
async def test_pending_alerts_are_marked_only_after_send(monkeypatch):
    jobs = [make_job(10), make_job(11)]
    sent_messages = []
    marked = []

    class FakeRepository:
        def __init__(self, _session):
            pass

        async def list_pending_notification(self):
            return jobs

        async def mark_notified(self, source_id, source):
            marked.append(source_id)

    class FakeClient:
        async def send_message(self, message):
            sent_messages.append(message)
            return f"SM{len(sent_messages)}"

    monkeypatch.setattr(notification_service, "JobPostRepository", FakeRepository)
    monkeypatch.setattr(notification_service, "TelegramBotClient", FakeClient)

    result = await notification_service.send_pending_job_alerts(object())

    assert result.pending == 2
    assert result.sent == 2
    assert marked == [10, 11]
    assert "Python Backend Developer" in sent_messages[0]
    assert "Chennai" in sent_messages[0]
    assert "https://example.test/10" in sent_messages[0]


@pytest.mark.asyncio
async def test_failed_alert_is_not_marked_notified(monkeypatch):
    jobs = [make_job(10)]
    marked = []

    class FakeRepository:
        def __init__(self, _session):
            pass

        async def list_pending_notification(self):
            return jobs

        async def mark_notified(self, source_id):
            marked.append(source_id)

    class FakeClient:
        async def send_message(self, _message):
            raise NotificationError(ErrorCode.TELEGRAM_SEND_FAILED, "not delivered")

    monkeypatch.setattr(notification_service, "JobPostRepository", FakeRepository)
    monkeypatch.setattr(notification_service, "TelegramBotClient", FakeClient)

    with pytest.raises(NotificationError):
        await notification_service.send_pending_job_alerts(object())
    assert marked == []
