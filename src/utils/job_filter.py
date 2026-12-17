import re

from pydantic import BaseModel
from src.settings import settings
from src.utils.experience import experience_ok, parse_min_experience


TARGET_CITIES = settings.TARGET_CITIES

OTHER_CITIES = [
    "pune", "mumbai", "navi mumbai", "thane", "noida", "gurgaon", "gurugram",
    "delhi", "new delhi", "indore", "ahmedabad", "kolkata", "jaipur", "surat",
    "nashik", "nasik", "nagpur", "coimbatore", "kochi", "cochin", "trivandrum",
    "thiruvananthapuram", "bhubaneswar", "lucknow", "chandigarh", "mysore",
    "mysuru", "vadodara", "bhopal", "mohali", "faridabad", "ghaziabad",
    "visakhapatnam", "vizag", "madurai", "mangalore", "patna", "ranchi",
    "raipur", "dehradun",
]


def _build_pattern(words: list[str]) -> re.Pattern:
    # Longest first so "navi mumbai" is tried before "mumbai".
    # \b makes it match whole words only, so "pune" won't match inside "punekar".
    ordered = sorted(words, key=len, reverse=True)
    return re.compile(
        r"\b(" + "|".join(re.escape(w) for w in ordered) + r")\b",
        re.IGNORECASE,
    )


_TARGET_PATTERN = _build_pattern([alias for aliases in TARGET_CITIES.values() for alias in aliases])
_OTHER_PATTERN = _build_pattern(OTHER_CITIES)


class FilterResult(BaseModel):
    passed: bool
    reason: str  # "ok", "no_city_in_title", "empty_title", "wrong_city:pune"


def _normalize(title: str) -> str:
    return " ".join(title.lower().split())




def stage1_title_filter(title: str) -> FilterResult:
    text = _normalize(title)
    if not text:
        return FilterResult(passed=True, reason="empty_title")

    # Rule 1: city
    has_target_city = bool(_TARGET_PATTERN.search(text))
    other = sorted(set(_OTHER_PATTERN.findall(text)))
    if not has_target_city and other:
        return FilterResult(passed=False, reason=f"wrong_city:{','.join(other)}")

    # Rule 2: experience
    min_years = parse_min_experience(text)
    if not experience_ok(min_years):
        return FilterResult(passed=False, reason=f"experience:min{min_years:g}")

    return FilterResult(
        passed=True,
        reason="ok" if has_target_city else "no_city_in_title",
    )
