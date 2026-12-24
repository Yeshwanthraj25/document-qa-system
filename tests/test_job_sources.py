import pytest

from src.settings import settings


def test_enabled_sources_preserve_order_and_skip_duplicates(monkeypatch):
    monkeypatch.setattr(settings, "ENABLED_JOB_SOURCES", ["findmyjobss", "jobviareferral", "findmyjobss"])
    assert [source.source for source in settings.get_job_sources()] == ["findmyjobss", "jobviareferral"]


def test_unknown_source_is_rejected(monkeypatch):
    monkeypatch.setattr(settings, "ENABLED_JOB_SOURCES", ["unknown"])
    with pytest.raises(ValueError, match="unknown"):
        settings.get_job_sources()
