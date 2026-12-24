from src.utils.job_fingerprint import application_fingerprint


def test_same_application_ignores_tracking_parameters():
    first = {"apply_link": "https://www.pepsicojobs.com/main/jobs/450745?utm_source=site"}
    second = {"apply_links": ["https://pepsicojobs.com/main/jobs/450745/"]}
    assert application_fingerprint(first) == application_fingerprint(second)
    assert application_fingerprint(first) is not None


def test_different_openings_and_generic_links():
    first = application_fingerprint({"apply_link": "https://example.com/jobs/123"})
    second = application_fingerprint({"apply_link": "https://example.com/jobs/456"})
    assert first != second
    assert application_fingerprint({"apply_links": ["https://example.com/careers", "https://t.me/channel"]}) is None


def test_google_forms_are_supported():
    assert application_fingerprint({"apply_link": "https://docs.google.com/forms/d/e/abc123/viewform"}) is not None
