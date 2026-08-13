import json
import os
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("LLM_API_KEY", "test-key")

from src.main import app  # noqa: E402
from src.llm.schema import EnrichRequest  # noqa: E402
from src.llm.parse import enrich, EnrichmentQuarantined  # noqa: E402

client = TestClient(app)


def test_stub_mode_returns_valid_schema_zero_calls():
    with patch("src.routes.enrich.config.LLM_STUB", True), \
         patch("src.routes.enrich.config.LLM_ENABLED", True), \
         patch("src.llm.client.get_client") as mock_client:
        r = client.post(
            "/enrich",
            json={"title": "Test", "price_gbp": 10.0, "rating_text": "Three"},
            headers={},
        )
        assert r.status_code == 200
        assert r.json()["category"] == "fiction"
        mock_client.assert_not_called()


def test_missing_field_returns_400_naming_field():
    r = client.post("/enrich", json={"title": "X"})
    assert r.status_code == 400
    assert r.json()["error"] == "price_gbp"


def test_wrong_type_returns_400():
    r = client.post("/enrich", json={"title": "X", "price_gbp": "nope", "rating_text": "Three"})
    assert r.status_code == 400


def test_invalid_enum_returns_400():
    r = client.post("/enrich", json={"title": "X", "price_gbp": 5.0, "rating_text": "Six"})
    assert r.status_code == 400
    assert r.json()["error"] == "rating_text"


def test_repair_retry_succeeds_on_second_attempt():
    req = EnrichRequest(title="T", description="d", price_gbp=10.0, rating_text="Three")
    with patch("src.llm.parse.call_model") as mock_call:
        mock_call.side_effect = [
            ('{"category": "invalid-cat", "summary": "x", "quality_flags": [], "confidence": 0.5}', {"input_tokens": 1, "output_tokens": 1, "duration_ms": 1, "attempt": 1}),
            ('{"category": "fiction", "summary": "x", "quality_flags": [], "confidence": 0.5}', {"input_tokens": 1, "output_tokens": 1, "duration_ms": 1, "attempt": 1}),
        ]
        result = enrich(req)
        assert result.category.value == "fiction"
        assert mock_call.call_count == 2


def test_quarantine_after_repair_also_fails():
    req = EnrichRequest(title="T", description="d", price_gbp=10.0, rating_text="Three")
    with patch("src.llm.parse.call_model") as mock_call:
        mock_call.side_effect = [
            ('{"category": "bad1", "summary": "x", "quality_flags": [], "confidence": 0.5}', {"input_tokens": 1, "output_tokens": 1, "duration_ms": 1, "attempt": 1}),
            ('{"category": "bad2", "summary": "x", "quality_flags": [], "confidence": 0.5}', {"input_tokens": 1, "output_tokens": 1, "duration_ms": 1, "attempt": 1}),
        ]
        with pytest.raises(EnrichmentQuarantined):
            enrich(req)


def test_code_fence_is_stripped():
    req = EnrichRequest(title="T", description="d", price_gbp=10.0, rating_text="Three")
    with patch("src.llm.parse.call_model") as mock_call:
        mock_call.return_value = (
            '```json\n{"category": "fiction", "summary": "x", "quality_flags": [], "confidence": 0.5}\n```',
            {"input_tokens": 1, "output_tokens": 1, "duration_ms": 1, "attempt": 1},
        )
        result = enrich(req)
        assert result.category.value == "fiction"


def test_never_returns_raw_model_text_on_quarantine():
    """The 422 response body must be our own error shape, never the model's raw text verbatim as the body."""
    req_json = {"title": "T", "description": "d", "price_gbp": 10.0, "rating_text": "Three"}
    with patch("src.llm.parse.call_model") as mock_call:
        mock_call.side_effect = [
            ("not json at all, definitely not", {"input_tokens": 1, "output_tokens": 1, "duration_ms": 1, "attempt": 1}),
            ("still not json", {"input_tokens": 1, "output_tokens": 1, "duration_ms": 1, "attempt": 1}),
        ]
        with patch("src.llm.config.LLM_STUB", False), patch("src.routes.enrich.config.LLM_STUB", False), patch("src.routes.enrich.config.LLM_ENABLED", True):
            r = client.post("/enrich", json=req_json)
            assert r.status_code == 422
            assert "not json at all" not in json.dumps(r.json())