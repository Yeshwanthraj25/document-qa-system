import pytest
from pydantic import ValidationError

from src.models.dto.response_model import JobExtraction
from src.utils.json_parser import parse_extraction_json


@pytest.mark.parametrize(
    "raw",
    [
        '{"company": "Acme"}',
        '```json\n{"company": "Acme"}\n```',
        'Here is the result:\n{"company": "Acme"}\nHope this helps.',
    ],
)
def test_parse_extraction_json_accepts_object_forms(raw):
    assert parse_extraction_json(raw) == {"company": "Acme"}


@pytest.mark.parametrize("raw", ["not json", "```json\n{invalid}\n```", "[1, 2]"])
def test_parse_extraction_json_rejects_invalid_or_non_object_json(raw):
    with pytest.raises(ValueError):
        parse_extraction_json(raw)


def test_job_extraction_defaults_optional_fields_when_omitted():
    extraction = JobExtraction.model_validate(parse_extraction_json("{}"))

    assert extraction.company is None
    assert extraction.role_title is None
    assert extraction.job_type == "unknown"
    assert extraction.locations == []
    assert extraction.eligible_batches == []
    assert extraction.summary == ""


def test_job_extraction_rejects_wrong_field_types():
    parsed = parse_extraction_json('{"locations": "Chennai"}')

    with pytest.raises(ValidationError):
        JobExtraction.model_validate(parsed)
