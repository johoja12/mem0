#!/usr/bin/env python3
"""Stdio MCP bridge for Mem0 Codex plugin installs.

The bridge speaks the same tool names as the hosted Mem0 MCP server while
routing requests through the plugin's shared hosted/self-hosted REST client.
"""

from __future__ import annotations

import json
import os
import sys
import traceback
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from _client import auth_headers, build_entity_url, build_request, build_url


SUPPORTED_PROTOCOL_VERSIONS = [
    "2025-11-25",
    "2025-06-18",
    "2025-03-26",
    "2024-11-05",
]


def _env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    return value if value not in (None, "") else default


def _api_key() -> str:
    api_key = _env("MEM0_API_KEY")
    if not api_key:
        raise RuntimeError("MEM0_API_KEY is required")
    return api_key


def _default_identity() -> dict[str, str]:
    identity: dict[str, str] = {}
    for env_name, key in (
        ("MEM0_USER_ID", "user_id"),
        ("MEM0_AGENT_ID", "agent_id"),
        ("MEM0_APP_ID", "app_id"),
        ("MEM0_RUN_ID", "run_id"),
    ):
        value = _env(env_name)
        if value:
            identity[key] = value
    return identity


def _clean_dict(value: dict[str, Any]) -> dict[str, Any]:
    return {key: item for key, item in value.items() if item is not None}


def _json_text(value: Any) -> str:
    return json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False)


def _result(value: Any, is_error: bool = False) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": _json_text(value)}],
        "isError": is_error,
    }


_urlopen_for_tests: Any = None


def set_urlopen_for_tests(urlopen: Any) -> None:
    global _urlopen_for_tests
    _urlopen_for_tests = urlopen


def _urlopen(request: urllib.request.Request):
    opener = _urlopen_for_tests or urllib.request.urlopen
    return opener(request, timeout=60)


def _request_json(request: urllib.request.Request) -> Any:
    try:
        with _urlopen(request) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Mem0 HTTP {exc.code}: {detail}") from exc

    return json.loads(raw) if raw else {}


def _request_without_body(endpoint: str, *, memory_id: str | None = None, query: dict[str, Any] | None = None) -> Any:
    url = build_url(endpoint, memory_id=memory_id)
    filtered_query = {key: value for key, value in (query or {}).items() if value is not None}
    if filtered_query:
        url += "?" + urllib.parse.urlencode(filtered_query)
    method = "DELETE" if endpoint == "delete_all" else "GET"
    request = urllib.request.Request(url, headers=auth_headers(_api_key()), method=method)
    return _request_json(request)


def _request_entity(endpoint: str, *, entity_type: str | None = None, entity_id: str | None = None) -> Any:
    url = build_entity_url(endpoint, entity_type=entity_type, entity_id=entity_id)
    method = "DELETE" if endpoint == "delete_entities" else "GET"
    request = urllib.request.Request(url, headers=auth_headers(_api_key()), method=method)
    return _request_json(request)


def tool_search_memories(
    query: str,
    top_k: int = 5,
    filters: dict[str, Any] | None = None,
    show_expired: bool | None = None,
    threshold: float | None = None,
    explain: bool | None = None,
) -> Any:
    merged_filters = {**_default_identity(), **(filters or {})}
    payload = _clean_dict(
        {
            "query": query,
            "filters": merged_filters or None,
            "top_k": top_k,
            "show_expired": show_expired,
            "threshold": threshold,
            "explain": explain,
        }
    )
    return _request_json(build_request("search", _api_key(), payload))


def tool_add_memory(
    text: str,
    role: str = "user",
    infer: bool = True,
    metadata: dict[str, Any] | None = None,
    user_id: str | None = None,
    agent_id: str | None = None,
    app_id: str | None = None,
    run_id: str | None = None,
    memory_type: str | None = None,
    expiration_date: str | None = None,
) -> Any:
    identity = {
        **_default_identity(),
        **_clean_dict({"user_id": user_id, "agent_id": agent_id, "app_id": app_id, "run_id": run_id}),
    }
    payload = _clean_dict(
        {
            "messages": [{"role": role, "content": text}],
            **identity,
            "metadata": metadata,
            "infer": infer,
            "memory_type": memory_type,
            "expiration_date": expiration_date,
        }
    )
    return _request_json(build_request("add", _api_key(), payload))


def tool_get_memories(
    user_id: str | None = None,
    agent_id: str | None = None,
    app_id: str | None = None,
    run_id: str | None = None,
    top_k: int | None = 20,
    show_expired: bool | None = None,
) -> Any:
    identity = {
        **_default_identity(),
        **_clean_dict({"user_id": user_id, "agent_id": agent_id, "app_id": app_id, "run_id": run_id}),
    }
    return _request_without_body("list", query={**identity, "top_k": top_k, "show_expired": show_expired})


def tool_get_memory(memory_id: str) -> Any:
    return _request_without_body("get", memory_id=memory_id)


def tool_update_memory(
    memory_id: str,
    text: str | None = None,
    metadata: dict[str, Any] | None = None,
    expiration_date: str | None = None,
) -> Any:
    payload = _clean_dict({"text": text, "metadata": metadata, "expiration_date": expiration_date})
    return _request_json(build_request("update", _api_key(), payload, memory_id=memory_id))


def tool_delete_memory(memory_id: str) -> Any:
    return _request_json(build_request("delete", _api_key(), memory_id=memory_id))


def tool_delete_all_memories(
    user_id: str | None = None,
    agent_id: str | None = None,
    run_id: str | None = None,
) -> Any:
    identity = {
        **_default_identity(),
        **_clean_dict({"user_id": user_id, "agent_id": agent_id, "run_id": run_id}),
    }
    return _request_without_body("delete_all", query=identity)


def tool_list_entities() -> Any:
    return _request_entity("list_entities")


def tool_delete_entities(entity_type: str, entity_id: str) -> Any:
    return _request_entity("delete_entities", entity_type=entity_type, entity_id=entity_id)


TOOLS = {
    "add_memory": {
        "description": "Store durable context in Mem0. Do not store secrets or short-lived task state.",
        "input_schema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Memory text to store."},
                "role": {"type": "string", "default": "user"},
                "infer": {"type": "boolean", "default": True},
                "metadata": {"type": "object"},
                "user_id": {"type": "string"},
                "agent_id": {"type": "string"},
                "app_id": {"type": "string"},
                "run_id": {"type": "string"},
                "memory_type": {"type": "string", "enum": ["procedural_memory"]},
                "expiration_date": {"type": "string", "description": "YYYY-MM-DD expiration date."},
            },
            "required": ["text"],
        },
        "handler": tool_add_memory,
    },
    "search_memories": {
        "description": "Search Mem0 memories for relevant prior context. Search before relying on memory.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "top_k": {"type": "integer", "default": 5, "minimum": 1, "maximum": 100},
                "filters": {"type": "object"},
                "show_expired": {"type": "boolean"},
                "threshold": {"type": "number"},
                "explain": {"type": "boolean"},
            },
            "required": ["query"],
        },
        "handler": tool_search_memories,
    },
    "get_memories": {
        "description": "List memories for the configured or supplied Mem0 identity.",
        "input_schema": {
            "type": "object",
            "properties": {
                "user_id": {"type": "string"},
                "agent_id": {"type": "string"},
                "app_id": {"type": "string"},
                "run_id": {"type": "string"},
                "top_k": {"type": "integer", "default": 20, "minimum": 1, "maximum": 1000},
                "show_expired": {"type": "boolean"},
            },
        },
        "handler": tool_get_memories,
    },
    "get_memory": {
        "description": "Fetch one Mem0 memory by id.",
        "input_schema": {"type": "object", "properties": {"memory_id": {"type": "string"}}, "required": ["memory_id"]},
        "handler": tool_get_memory,
    },
    "update_memory": {
        "description": "Update one Mem0 memory.",
        "input_schema": {
            "type": "object",
            "properties": {
                "memory_id": {"type": "string"},
                "text": {"type": "string"},
                "metadata": {"type": "object"},
                "expiration_date": {"type": "string"},
            },
            "required": ["memory_id"],
        },
        "handler": tool_update_memory,
    },
    "delete_memory": {
        "description": "Delete one Mem0 memory by id.",
        "input_schema": {"type": "object", "properties": {"memory_id": {"type": "string"}}, "required": ["memory_id"]},
        "handler": tool_delete_memory,
    },
    "delete_all_memories": {
        "description": "Delete all memories for a supplied user, agent, or run identity.",
        "input_schema": {
            "type": "object",
            "properties": {
                "user_id": {"type": "string"},
                "agent_id": {"type": "string"},
                "run_id": {"type": "string"},
            },
        },
        "handler": tool_delete_all_memories,
    },
    "list_entities": {
        "description": "List Mem0 user, agent, and run entities.",
        "input_schema": {"type": "object", "properties": {}},
        "handler": tool_list_entities,
    },
    "delete_entities": {
        "description": "Delete all memories for a Mem0 entity.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_type": {"type": "string", "enum": ["user", "agent", "run"]},
                "entity_id": {"type": "string"},
            },
            "required": ["entity_type", "entity_id"],
        },
        "handler": tool_delete_entities,
    },
}


def _call_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    tool = TOOLS.get(name)
    if tool is None:
        raise KeyError(f"Unknown tool: {name}")
    schema_props = tool["input_schema"].get("properties", {})
    filtered_args = {key: value for key, value in arguments.items() if key in schema_props}
    return _result(tool["handler"](**filtered_args))


def handle_request(request: dict[str, Any]) -> dict[str, Any] | None:
    method = request.get("method") or ""
    params = request.get("params") or {}
    req_id = request.get("id")

    if method == "initialize":
        client_version = params.get("protocolVersion", SUPPORTED_PROTOCOL_VERSIONS[-1])
        negotiated = client_version if client_version in SUPPORTED_PROTOCOL_VERSIONS else SUPPORTED_PROTOCOL_VERSIONS[0]
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": negotiated,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "mem0", "version": "0.1.0"},
                "instructions": (
                    "Use Mem0 only for durable non-secret memory. Search before relying on or adding memory. "
                    "Save stable preferences, recurring workflows, project facts, infrastructure facts, "
                    "decisions, and corrections. Do not store secrets or transient task details."
                ),
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method.startswith("notifications/"):
        return None

    if method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "tools": [
                    {"name": name, "description": tool["description"], "inputSchema": tool["input_schema"]}
                    for name, tool in TOOLS.items()
                ]
            },
        }

    if method == "tools/call":
        try:
            result = _call_tool(params.get("name", ""), params.get("arguments") or {})
        except Exception as exc:
            print(traceback.format_exc(), file=sys.stderr)
            result = _result({"error": str(exc)}, is_error=True)
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    if req_id is None:
        return None
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Unknown method: {method}"}}


def main() -> None:
    while True:
        line = sys.stdin.readline()
        if not line:
            break
        line = line.strip()
        if not line:
            continue
        try:
            response = handle_request(json.loads(line))
            if response is not None:
                sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
                sys.stdout.flush()
        except KeyboardInterrupt:
            break
        except Exception:
            print(traceback.format_exc(), file=sys.stderr)


if __name__ == "__main__":
    main()
