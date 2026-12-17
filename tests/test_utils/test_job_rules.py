import pytest

from src.models.dto.response_model import JobExtraction
from src.utils.job_rules import evaluate_job

TARGETS = ["chennai", "bangalore", "hyderabad"]
YEAR = 2025


def make_job(**overrides) -> JobExtraction:
    base = dict(
        company=None, role_title=None, job_type="unknown",
        locations=[], min_experience_years=None, max_experience_years=None,
        eligible_batches=[], apply_link=None, summary="",
    )
    return JobExtraction(**{**base, **overrides})


def run(**overrides):
    return evaluate_job(make_job(**overrides), TARGETS, YEAR)


def test_all_empty_passes_with_flag():
    d = run()
    assert d.passed and "location_unverified" in d.flags

@pytest.mark.parametrize("locations", [["Chennai"], ["Bengaluru"], ["Secunderabad"],
                                       ["Pune", "Chennai"], ["Chennai (Remote)"], ["Hyderabad / Pune"]])
def test_location_passes(locations):
    d = run(locations=locations)
    assert d.passed and d.flags == []

def test_wrong_city_rejects():
    d = run(locations=["Pune"])
    assert not d.passed and d.reasons == ["wrong_city:pune"]

def test_remote_passes_with_flag():
    d = run(locations=["Remote"])
    assert d.passed and "location_unverified" in d.flags

@pytest.mark.parametrize("min_years, passed", [(0, True), (1, True), (None, True), (2, False), (3, False)])
def test_experience(min_years, passed):
    assert run(locations=["Chennai"], min_experience_years=min_years).passed is passed

@pytest.mark.parametrize("batches, passed", [([2026, 2027], False), ([2024, 2025, 2026], True), ([], True)])
def test_batch(batches, passed):
    assert run(locations=["Chennai"], eligible_batches=batches).passed is passed


def test_batch_filter_is_skipped_when_graduation_year_is_not_configured():
    decision = evaluate_job(
        make_job(locations=["Chennai"], eligible_batches=[2027]),
        TARGETS,
        graduation_year=None,
    )

    assert decision.passed

def test_multiple_reasons_are_all_reported():
    d = run(locations=["Pune"], min_experience_years=3)
    assert not d.passed and len(d.reasons) == 2
