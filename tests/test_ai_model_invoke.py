import json

from src.client.ai_model_invoke import _read_answer


def test_read_answer_accepts_cloudflare_text_response():
    assert _read_answer({"result": {"response": "  answer  "}}) == "answer"


def test_read_answer_serializes_cloudflare_json_response():
    answer = _read_answer({"result": {"response": {"company": "Example"}}})

    assert json.loads(answer) == {"company": "Example"}


def test_read_answer_accepts_choices_response_shape():
    body = {"result": {"choices": [{"message": {"content": "  answer  "}}]}}

    assert _read_answer(body) == "answer"
