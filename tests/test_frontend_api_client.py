import httpx
import pytest

from frontend import api_client


def test_send_hybrid_research_posts_request_and_returns_json(monkeypatch):
    captured = {}

    def fake_post(url, json, timeout):
        captured.update(url=url, payload=json, timeout=timeout)
        return httpx.Response(
            200,
            json={"retrieval_status": "insufficient", "web_sources": []},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(api_client.httpx, "post", fake_post)

    result = api_client.send_hybrid_research(
        question="What changed recently?",
        document_id="doc-123",
        top_k=4,
        min_score=0.25,
        sufficiency_score=0.6,
        web_max_results=3,
    )

    assert result["retrieval_status"] == "insufficient"
    assert captured["url"] == api_client.HYBRID_RESEARCH_ENDPOINT
    assert captured["payload"] == {
        "question": "What changed recently?",
        "document_id": "doc-123",
        "top_k": 4,
        "min_score": 0.25,
        "sufficiency_score": 0.6,
        "web_max_results": 3,
    }
    assert captured["timeout"] == api_client.REQUEST_TIMEOUT


def test_send_hybrid_research_wraps_http_errors(monkeypatch):
    def fake_post(url, **kwargs):
        return httpx.Response(
            502,
            json={"detail": "Research model failed."},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(api_client.httpx, "post", fake_post)

    with pytest.raises(api_client.APIClientError, match="HTTP 502"):
        api_client.send_hybrid_research(question="What changed recently?")
