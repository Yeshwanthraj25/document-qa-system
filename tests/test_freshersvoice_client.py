from datetime import date

import pytest

from src.client.freshersvoice_client import listing_rows, parse_deadline


@pytest.mark.parametrize(
    ("value", "published", "expected"),
    [
        ("31 December", date(2026, 12, 3), date(2026, 12, 31)),
        ("2 January", date(2026, 12, 20), date(2027, 1, 2)),
        ("12 November 2025", date(2026, 12, 1), date(2025, 11, 12)),
        ("ASAP", date(2026, 12, 1), None),
        ("20 - 31 December", date(2026, 12, 1), None),
        ("31 February", date(2026, 12, 1), None),
    ],
)
def test_parse_deadline(value, published, expected):
    assert parse_deadline(value, published) == expected


def test_listing_rows_only_accepts_source_links():
    html = """
    <table><tr><th>Company</th><th>Role</th><th>Last Date</th></tr>
    <tr><td><a href="/example">Example</a></td><td>Developer</td><td>31 December</td></tr>
    <tr><td><a href="https://other.example/job">Other</a></td><td>QA</td><td>ASAP</td></tr>
    </table>
    """
    assert listing_rows(html, "https://www.freshersvoice.com") == [
        ("Example", "Developer", "31 December", "https://www.freshersvoice.com/example")
    ]
