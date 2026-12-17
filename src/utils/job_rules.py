import re

from src.models.dto.response_model import JobExtraction, RuleDecision
from src.utils.job_filter import TARGET_CITIES 
from src.utils.experience import experience_ok
from src.settings import settings

_NON_SPECIFIC = ("remote", "work from home", "wfh", "pan india", "multiple", "anywhere", "hybrid")


def _mentions_target_city(location: str, target_cities: list[str]) -> bool:
    """True if the location text contains any alias of any target city.

    Works on whole strings like "Chennai (Remote)" or "Hyderabad / Pune",
    because it searches inside the text instead of comparing it for equality.
    """
    for city in target_cities:
        for alias in TARGET_CITIES.get(city, [city]):
            if re.search(rf"\b{re.escape(alias)}\b", location, re.IGNORECASE):
                return True
    return False


def _is_non_specific(location: str) -> bool:
    return any(word in location for word in _NON_SPECIFIC)


def _check_location(locations: list[str], target_cities: list[str], flags: list[str]) -> str | None:
    """Return a rejection reason, or None if the job passes the location rule."""
    cleaned = [loc.strip().lower() for loc in locations if loc and loc.strip()]

    if not cleaned:
        flags.append("location_unverified")
        return None
    if any(_mentions_target_city(loc, target_cities) for loc in cleaned):
        return None
    if any(_is_non_specific(loc) for loc in cleaned):
        flags.append("location_unverified")
        return None
    return "wrong_city:" + ",".join(sorted(set(cleaned)))


def _check_batch(batches: list[int], graduation_year: int | None) -> str | None:
    if graduation_year is not None and batches and graduation_year not in batches:
        return "batch:" + ",".join(str(y) for y in sorted(batches))
    return None


def evaluate_job(
    job: JobExtraction,
    target_cities: list[str],
    graduation_year: int | None,
    max_min_experience: float = settings.MAX_ALLOWED_MIN_EXPERIENCE,
) -> RuleDecision:
    reasons: list[str] = []
    flags: list[str] = []

    # Collect every problem instead of stopping at the first one,
    # so the stored record says everything that was wrong.
    location_reason = _check_location(job.locations, target_cities, flags)
    if location_reason:
        reasons.append(location_reason)

    if not experience_ok(job.min_experience_years, max_min_experience):
        reasons.append(f"experience:min{job.min_experience_years:g}")

    batch_reason = _check_batch(job.eligible_batches, graduation_year)
    if batch_reason:
        reasons.append(batch_reason)

    return RuleDecision(passed=not reasons, reasons=reasons, flags=flags)
