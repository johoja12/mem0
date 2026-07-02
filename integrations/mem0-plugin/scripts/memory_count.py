#!/usr/bin/env python3
"""Fetch a scoped Mem0 memory count for SessionStart banners."""

from __future__ import annotations

import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _client import build_request, is_self_hosted
from _identity import resolve_api_key, resolve_user_id


def _filters(user_id: str, project_id: str) -> dict:
    if os.environ.get("MEM0_GLOBAL_SEARCH", "false") == "true":
        return {"OR": [{"user_id": "*"}]}
    return {"AND": [{"user_id": user_id}, {"app_id": project_id}]}


def _count_from_response(result) -> int:
    if isinstance(result, dict):
        if isinstance(result.get("count"), int):
            return result["count"]
        if isinstance(result.get("results"), list):
            return len(result["results"])
    if isinstance(result, list):
        return len(result)
    return 0


def fetch_memory_count(api_key: str, user_id: str, project_id: str) -> int:
    filters = _filters(user_id, project_id)
    if is_self_hosted():
        payload = {"query": "recent activity", "top_k": 1, "threshold": 0.0, "filters": filters}
        req = build_request("search", api_key, payload)
    else:
        req = build_request("list", api_key, {"filters": filters})

    with urllib.request.urlopen(req, timeout=5) as response:
        result = json.loads(response.read())
    return _count_from_response(result)


def main() -> int:
    api_key = resolve_api_key()
    if not api_key:
        print("?")
        return 0
    user_id = os.environ.get("MEM0_RESOLVED_USER_ID") or resolve_user_id()
    project_id = os.environ.get("MEM0_PROJECT_ID", "")
    try:
        print(fetch_memory_count(api_key, user_id, project_id))
    except Exception:
        print("?")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

