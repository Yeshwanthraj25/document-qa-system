import json
import re


def parse_extraction_json(raw: str) -> dict:
    """Parse a JSON object from a model response, tolerating fences and chatter."""
    cleaned = re.sub(r"```(?:json)?", "", raw, flags=re.IGNORECASE).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError("Response does not contain a JSON object")

    parsed = json.loads(cleaned[start : end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("Extraction response must be a JSON object")
    return parsed
