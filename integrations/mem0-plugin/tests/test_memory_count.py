"""Tests for memory_count.py."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch


def test_fetch_memory_count_uses_self_hosted_search(monkeypatch):
    from memory_count import fetch_memory_count

    captured = {}

    def mock_urlopen(req, timeout=None):
        captured["url"] = req.full_url
        captured["headers"] = dict(req.header_items())
        captured["body"] = json.loads(req.data.decode("utf-8"))
        resp = MagicMock()
        resp.read.return_value = json.dumps({"results": [{"id": "one"}, {"id": "two"}]}).encode()
        resp.__enter__ = lambda s: s
        resp.__exit__ = MagicMock(return_value=False)
        return resp

    monkeypatch.setenv("MEM0_MODE", "self_hosted")
    monkeypatch.setenv("MEM0_BASE_URL", "http://mem0.local")

    with patch("urllib.request.urlopen", side_effect=mock_urlopen):
        count = fetch_memory_count("self-key", "user", "proj")

    assert count == 2
    assert captured["url"] == "http://mem0.local/search"
    assert captured["headers"]["X-api-key"] == "self-key"
    assert captured["body"] == {
        "query": "recent activity",
        "top_k": 1,
        "threshold": 0.0,
        "filters": {"user_id": "user", "app_id": "proj"},
    }


def test_fetch_memory_count_uses_hosted_count_when_available(monkeypatch):
    from memory_count import fetch_memory_count

    captured = {}

    def mock_urlopen(req, timeout=None):
        captured["url"] = req.full_url
        captured["headers"] = dict(req.header_items())
        captured["body"] = json.loads(req.data.decode("utf-8"))
        resp = MagicMock()
        resp.read.return_value = json.dumps({"count": 42, "results": []}).encode()
        resp.__enter__ = lambda s: s
        resp.__exit__ = MagicMock(return_value=False)
        return resp

    monkeypatch.delenv("MEM0_MODE", raising=False)
    monkeypatch.delenv("MEM0_BASE_URL", raising=False)

    with patch("urllib.request.urlopen", side_effect=mock_urlopen):
        count = fetch_memory_count("hosted-key", "user", "proj")

    assert count == 42
    assert captured["url"] == "https://api.mem0.ai/v3/memories/"
    assert captured["headers"]["Authorization"] == "Token hosted-key"
    assert captured["body"] == {"filters": {"AND": [{"user_id": "user"}, {"app_id": "proj"}]}}

