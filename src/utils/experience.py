import re
from src.settings import settings


# "0-2 years", "0 – 1 yr", "1 to 3 years", "0-2+ years" (hyphen, en dash, em dash, or "to")
_RANGE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:-|–|—|to)\s*(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\b"
)
# "2+ years"
_PLUS = re.compile(r"(\d+(?:\.\d+)?)\s*\+\s*(?:years?|yrs?)\b")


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
