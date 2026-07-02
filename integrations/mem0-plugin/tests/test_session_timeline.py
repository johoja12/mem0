"""Tests for session_timeline.py API routing."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch


def test_fetch_recent_memories_uses_self_hosted_endpoint(monkeypatch):
    from session_timeline import fetch_recent_memories

    captured = {}

    def mock_urlopen(req, timeout=None):
        captured["url"] = req.full_url
        captured["headers"] = dict(req.header_items())
        captured["body"] = json.loads(req.data.decode("utf-8"))
        resp = MagicMock()
        resp.read.return_value = json.dumps({"results": [{"id": "abc", "memory": "recent work"}]}).encode()
        resp.__enter__ = lambda s: s
        resp.__exit__ = MagicMock(return_value=False)
        return resp

    monkeypatch.setenv("MEM0_MODE", "self_hosted")
    monkeypatch.setenv("MEM0_BASE_URL", "http://mem0.local")

    with patch("urllib.request.urlopen", side_effect=mock_urlopen):
        results = fetch_recent_memories("self-key", "user", "proj")

    assert results == [{"id": "abc", "memory": "recent work"}]
    assert captured["url"] == "http://mem0.local/search"
    assert captured["headers"]["X-api-key"] == "self-key"
    assert captured["body"]["query"] == "recent activity"
    assert captured["body"]["filters"] == {"user_id": "user", "app_id": "proj"}

