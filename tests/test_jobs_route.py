from fastapi.testclient import TestClient

from main import app
from src.models.dto.response_model import JobExtraction, JobScrapeSummary, NotificationSummary
from src.routes import jobs_route


def test_extract_job_route_returns_structured_extraction(monkeypatch):
    async def fake_extract_job(title, text):
        assert title == "Python Developer"
        assert text == "A sample job post"
        return JobExtraction(
            company="Example",
            role_title="Python Developer",
            locations=["Chennai"],
            min_experience_years=0,
        )

    monkeypatch.setattr(jobs_route, "extract_job", fake_extract_job)

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/jobs/extract",
            json={"title": "Python Developer", "text": "A sample job post"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "success"
    assert body["data"]["company"] == "Example"
    assert body["data"]["job_type"] == "unknown"


def test_scrape_route_runs_pipeline_and_returns_counts(monkeypatch):
    async def fake_scrape_jobs(session, max_pages):
        assert max_pages == 2
        return JobScrapeSummary(
            pages_fetched=1,
            posts_seen=3,
            inserted=2,
            duplicates=1,
            pending_reprocessed=0,
            rejected_title=1,
            extraction_failed=0,
            matched=1,
            rejected_rules=0,
            stopped_at_existing=True,
        )

    monkeypatch.setattr(jobs_route, "scrape_jobs", fake_scrape_jobs)

    with TestClient(app) as client:
        response = client.post("/api/v1/jobs/scrape?max_pages=2")

    assert response.status_code == 200
    body = response.json()
    assert body["data"]["inserted"] == 2
    assert body["data"]["rejected_title"] == 1
    assert body["data"]["stopped_at_existing"] is True


def test_notify_route_returns_delivery_counts(monkeypatch):
    async def fake_send_pending_job_alerts(session):
        return NotificationSummary(pending=3, sent=3)

    monkeypatch.setattr(jobs_route, "send_pending_job_alerts", fake_send_pending_job_alerts)

    with TestClient(app) as client:
        response = client.post("/api/v1/jobs/notify")

    assert response.status_code == 200
    assert response.json()["data"] == {"pending": 3, "sent": 3}
