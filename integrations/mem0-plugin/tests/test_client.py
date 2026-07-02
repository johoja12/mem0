"""Tests for _client.py -- hosted/self-hosted API routing."""

from __future__ import annotations

import json


def _payload_from_request(req) -> dict:
    return json.loads(req.data.decode("utf-8"))


def test_build_request_defaults_to_hosted_search(monkeypatch):
    from _client import build_request

    monkeypatch.delenv("MEM0_MODE", raising=False)
    monkeypatch.delenv("MEM0_BASE_URL", raising=False)

    req = build_request(
        "search",
        "test-key",
        {
            "query": "auth decisions",
            "top_k": 3,
            "filters": {"AND": [{"user_id": "user-1"}, {"app_id": "project-1"}]},
        },
    )

    assert req.full_url == "https://api.mem0.ai/v3/memories/search/"
    assert req.get_header("Authorization") == "Token test-key"
    assert req.get_header("X-api-key") is None
    assert _payload_from_request(req)["filters"] == {"AND": [{"user_id": "user-1"}, {"app_id": "project-1"}]}


def test_build_request_uses_self_hosted_search_endpoint_and_auth(monkeypatch):
    from _client import build_request

    monkeypatch.setenv("MEM0_MODE", "self_hosted")
    monkeypatch.setenv("MEM0_BASE_URL", "http://192.168.20.65:8888/")

    req = build_request(
        "search",
        "self-key",
        {
            "query": "auth decisions",
            "top_k": 5,
            "filters": {
                "AND": [
                    {"user_id": "user-1"},
                    {"app_id": "project-1"},
                    {"metadata": {"type": "decision"}},
                    {"metadata": {"branch": "main"}},
                ]
            },
            "rerank": True,
        },
    )

    assert req.full_url == "http://192.168.20.65:8888/search"
    assert req.get_header("X-api-key") == "self-key"
    assert req.get_header("Authorization") is None
    assert _payload_from_request(req) == {
        "query": "auth decisions",
        "top_k": 5,
        "filters": {
            "user_id": "user-1",
            "app_id": "project-1",
            "type": "decision",
            "branch": "main",
        },
    }


def test_prepare_payload_moves_app_id_into_metadata_for_self_hosted_add(monkeypatch):
    from _client import build_request

    monkeypatch.setenv("MEM0_MODE", "self-hosted")
    monkeypatch.setenv("MEM0_BASE_URL", "http://mem0.local")

    req = build_request(
        "add",
        "self-key",
        {
            "messages": [{"role": "user", "content": "Use pgvector for memory search."}],
            "user_id": "user-1",
            "app_id": "project-1",
            "run_id": "session-1",
            "metadata": {"type": "decision"},
            "infer": True,
        },
    )

    assert req.full_url == "http://mem0.local/memories"
    assert _payload_from_request(req) == {
        "messages": [{"role": "user", "content": "Use pgvector for memory search."}],
        "user_id": "user-1",
        "run_id": "session-1",
        "metadata": {"type": "decision", "app_id": "project-1"},
        "infer": True,
    }


def test_build_url_supports_memory_id_for_self_hosted_update(monkeypatch):
    from _client import build_request

    monkeypatch.setenv("MEM0_MODE", "selfhosted")
    monkeypatch.setenv("MEM0_BASE_URL", "http://mem0.local/api")

    req = build_request("update", "self-key", {"text": "updated"}, memory_id="memory/id")

    assert req.full_url == "http://mem0.local/api/memories/memory%2Fid"
    assert req.get_method() == "PUT"
    assert _payload_from_request(req) == {"text": "updated"}

