import pytest

from src.utils.job_filter import stage1_title_filter

CASES = [
    # the 10 real titles from your run
    ("🎮Indium Hiring Freshers – Game Tester / Game Testing Jobs in Bangalore |", True, "ok"),
    ("🚀 YASH Technologies Hiring: Associate Consultant – SCM AI | Junior AI Developer | Pune", False, "wrong_city"),
    ("🚀Cognizant GenC Recruitment 2026 – Off-Campus Hiring for Freshers | 2024, 2025 & 2026 Graduates |", True, "no_city_in_title"),
    ("🚀Siemens Hiring Software Development Engineer – CFD | Freshers | Hyderabad | Salary ₹18–24 LPA |", True, "ok"),
    ("🚀Deloitte USI Hiring 2026 – Services Support Associate II | Hyderabad | 0–2 Years |", True, "ok"),
    ("🚀 American Chase Hiring 2026: Associate System Engineer Job for Freshers in Indore | 2025 & 2026 Batch", False, "wrong_city"),
    ("🚀 eCodeSoft Solutions Hiring 2026: Internship & Experienced Job Openings in Ahmedabad | PHP, Laravel", False, "wrong_city"),
    ("🚀 Augmented Systems LLP Hiring 2026 – Service Desk Analyst (L1) & SOC Analyst (L1) | 0–1 Years | Ahmedabad", False, "wrong_city"),
    ("🚀super.money Hiring SDE 1 – Java Developer | 2025 Graduates | Immediate Joiners |", True, "no_city_in_title"),
    ("🚀 Salesforce Trainee Hiring at Champions Group | Freshers & Interns | Bangalore", True, "ok"),
    # edge cases
    ("Hiring Freshers | Hyderabad | Pune", True, "ok"),            # one of your cities wins
    ("Software Engineer Trainee | Bengaluru", True, "ok"),          # alias
    ("Associate Engineer | Secunderabad", True, "ok"),             # alias
    ("ASSOCIATE ENGINEER | CHENNAI", True, "ok"),                  # case
    ("Hiring in Navi Mumbai and Thane", False, "wrong_city"),      # multi-word city
    ("Pan India Hiring | Multiple Locations | Remote", True, "no_city_in_title"),
    ("", True, "empty_title"),
        ("Acme Hiring QA Automation | 3–5 Years Experience | Bangalore", False, "experience"),
    ("Acme Hiring | 0–1 Year Experience | Chennai", True, "ok"),
    ("Acme | 1–3 Years | Hyderabad", True, "ok"),
    ("Acme | 0–5 Years | Chennai", True, "ok"),
    ("Acme | 0 to 2 years | Chennai", True, "ok"),
    ("Acme | 2+ Years | Chennai", False, "experience"),
    ("Acme | ₹18–24 LPA | Chennai", True, "ok"),                         # salary range, not years
    ("Role A 0–1 Years & Role B 3–5 Years | Chennai", True, "ok"),      # lowest minimum wins
    ("Acme | 6 months experience | Chennai", True, "ok"),               # not parsed, passes
]


@pytest.mark.parametrize("title, expected_passed, expected_reason", CASES)
def test_stage1_title_filter(title, expected_passed, expected_reason):
    result = stage1_title_filter(title)
    assert result.passed == expected_passed
    assert result.reason.startswith(expected_reason)