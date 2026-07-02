"""Shared Mem0 API routing for hosted and self-hosted deployments."""

from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from copy import deepcopy
from typing import Any


HOSTED_API_BASE = "https://api.mem0.ai"

HOSTED_ENDPOINTS = {
    "search": ("POST", "/v3/memories/search/"),
    "add": ("POST", "/v3/memories/add/"),
    "list": ("POST", "/v3/memories/"),
    "get": ("GET", "/v3/memories/{memory_id}/"),
    "update": ("PUT", "/v3/memories/{memory_id}/"),
    "delete": ("DELETE", "/v3/memories/{memory_id}/"),
    "delete_all": ("DELETE", "/v3/memories/"),
}

SELF_HOSTED_ENDPOINTS = {
    "search": ("POST", "/search"),
    "add": ("POST", "/memories"),
    "list": ("GET", "/memories"),
    "get": ("GET", "/memories/{memory_id}"),
    "update": ("PUT", "/memories/{memory_id}"),
    "delete": ("DELETE", "/memories/{memory_id}"),
    "delete_all": ("DELETE", "/memories"),
    "list_entities": ("GET", "/entities"),
    "delete_entities": ("DELETE", "/entities/{entity_type}/{entity_id}"),
}


def is_self_hosted() -> bool:
    mode = os.environ.get("MEM0_MODE", "").strip().lower().replace("-", "_")
    if mode in {"self_hosted", "selfhosted"}:
        return True
    if mode in {"hosted", "cloud", "platform"}:
        return False
    return bool(os.environ.get("MEM0_BASE_URL", "").strip())


def api_base_url() -> str:
    if is_self_hosted():
        return os.environ.get("MEM0_BASE_URL", "http://127.0.0.1:8888").rstrip("/")
    return HOSTED_API_BASE


def auth_headers(api_key: str) -> dict[str, str]:
    if is_self_hosted():
        return {"X-API-Key": api_key, "Content-Type": "application/json"}
    return {"Authorization": f"Token {api_key}", "Content-Type": "application/json"}


def _flatten_self_hosted_filter_clause(clause: dict[str, Any], result: dict[str, Any]) -> None:
    for key, value in clause.items():
        if key == "metadata" and isinstance(value, dict):
            result.update(value)
        elif key in {"AND", "OR"} and isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    _flatten_self_hosted_filter_clause(item, result)
        else:
            result[key] = value


def flatten_filters(filters: Any) -> Any:
    if not is_self_hosted() or not isinstance(filters, dict):
        return filters

    flattened: dict[str, Any] = {}
    _flatten_self_hosted_filter_clause(filters, flattened)
    return flattened


def prepare_payload(endpoint: str, payload: dict[str, Any] | None) -> dict[str, Any] | None:
    if payload is None:
        return None

    prepared = deepcopy(payload)
    if not is_self_hosted():
        return prepared

    if "filters" in prepared:
        prepared["filters"] = flatten_filters(prepared["filters"])
    prepared.pop("rerank", None)

    if endpoint == "add" and prepared.get("app_id"):
        metadata = dict(prepared.get("metadata") or {})
        metadata.setdefault("app_id", prepared.pop("app_id"))
        prepared["metadata"] = metadata

    return prepared


def _endpoint_config(endpoint: str) -> tuple[str, str]:
    endpoints = SELF_HOSTED_ENDPOINTS if is_self_hosted() else HOSTED_ENDPOINTS
    if endpoint not in endpoints:
        raise ValueError(f"unknown Mem0 endpoint: {endpoint}")
    return endpoints[endpoint]


def build_url(endpoint: str, memory_id: str | None = None) -> str:
    _method, path = _endpoint_config(endpoint)
    if "{memory_id}" in path:
        if not memory_id:
            raise ValueError(f"memory_id is required for endpoint: {endpoint}")
        path = path.format(memory_id=urllib.parse.quote(memory_id, safe=""))
    return api_base_url() + path


def build_entity_url(endpoint: str, entity_type: str | None = None, entity_id: str | None = None) -> str:
    _method, path = _endpoint_config(endpoint)
    if "{entity_type}" in path or "{entity_id}" in path:
        if not entity_type or not entity_id:
            raise ValueError(f"entity_type and entity_id are required for endpoint: {endpoint}")
        path = path.format(
            entity_type=urllib.parse.quote(entity_type, safe=""),
            entity_id=urllib.parse.quote(entity_id, safe=""),
        )
    return api_base_url() + path


def build_request(
    endpoint: str,
    api_key: str,
    payload: dict[str, Any] | None = None,
    *,
    memory_id: str | None = None,
) -> urllib.request.Request:
    method, _path = _endpoint_config(endpoint)
    prepared = prepare_payload(endpoint, payload)
    body = json.dumps(prepared).encode("utf-8") if prepared is not None else None
    return urllib.request.Request(
        build_url(endpoint, memory_id=memory_id),
        data=body,
        headers=auth_headers(api_key),
        method=method,
    )
