import pytest

from src.utils.job_filter import experience_ok, parse_min_experience

@pytest.mark.parametrize("text, expected", [
    ("0–2 Years", 0),
    ("3-5 years experience", 3),
    ("2+ years", 2),
    ("0.5 - 1 yrs", 0.5),
    ("1 to 3 years", 1),
    ("₹18–24 LPA", None),
    ("no range here", None),
])
def test_parse_min_experience(text, expected):
    assert parse_min_experience(text) == expected

@pytest.mark.parametrize("value, expected", [(None, True), (0, True), (1, True), (1.5, False), (3, False)])
def test_experience_ok(value, expected):
    assert experience_ok(value) is expected