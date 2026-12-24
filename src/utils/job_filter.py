import re

from pydantic import BaseModel
from src.settings import settings


# "0-2 years", "0 – 1 yr", "1 to 3 years", "0-2+ years" (hyphen, en dash, em dash, or "to")
_RANGE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:-|–|—|to)\s*(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\b"
)
# "2+ years"
_PLUS = re.compile(r"(\d+(?:\.\d+)?)\s*\+\s*(?:years?|yrs?)\b")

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



def parse_min_experience(text: str) -> float | None:
    """Return the lowest minimum-experience figure found in the text, or None.

    If a post lists several roles ("0-1 years & 3-5 years"), the lowest minimum
    wins, because you only need one role you could apply for.
    """
    text = text.lower()
    minimums = [float(m.group(1)) for m in _RANGE.finditer(text)]
    minimums += [float(m.group(1)) for m in _PLUS.finditer(text)]
    return min(minimums) if minimums else None


def experience_ok(
    min_years: float | None,
    max_min_experience: float | None = None,
) -> bool:
    """None (not stated) passes. Otherwise the minimum must be within your limit."""
    limit = (
        settings.MAX_ALLOWED_MIN_EXPERIENCE
        if max_min_experience is None
        else max_min_experience
    )
    return min_years is None or min_years <= limit


def _build_pattern(words: list[str]) -> re.Pattern:
    # Longest first so "navi mumbai" is tried before "mumbai".
    # \b makes it match whole words only, so "pune" won't match inside "punekar".
    ordered = sorted(words, key=len, reverse=True)
    return re.compile(
        r"\b(" + "|".join(re.escape(w) for w in ordered) + r")\b",
        re.IGNORECASE,
    )


def mentions_target_city(location: str, target_cities: list[str]) -> bool:
    """Check whether text contains a target city or one of its aliases."""
    return any(
        re.search(rf"\b{re.escape(alias)}\b", location, re.IGNORECASE)
        for city in target_cities
        for alias in TARGET_CITIES.get(city, [city])
    )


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

    # city based filter 
    has_target_city = mentions_target_city(text, list(TARGET_CITIES))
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
