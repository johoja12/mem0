"""Tests for the self-hosted compatible Codex MCP bridge."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path


PLUGIN_ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = PLUGIN_ROOT / "scripts" / "mem0_mcp_server.py"


def load_module():
    spec = importlib.util.spec_from_file_location("mem0_mcp_server", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


class FakeUrlopen:
    def __init__(self):
        self.calls = []

    def __call__(self, request, timeout=60):
        body = json.loads(request.data.decode("utf-8")) if request.data else None
        self.calls.append(
            {
                "url": request.full_url,
                "method": request.get_method(),
                "headers": dict(request.header_items()),
                "body": body,
                "timeout": timeout,
            }
        )
        return FakeResponse({"ok": True})


def call_tool(module, name, arguments):
    return module.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
    )


def test_tools_list_uses_official_mem0_tool_names():
    module = load_module()

    response = module.handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})

    tool_names = {tool["name"] for tool in response["result"]["tools"]}
    assert {
        "add_memory",
        "search_memories",
        "get_memories",
        "get_memory",
        "update_memory",
        "delete_memory",
        "delete_all_memories",
        "list_entities",
        "delete_entities",
    }.issubset(tool_names)
    assert not any(name.startswith("mem0_") for name in tool_names)


def test_search_memories_posts_self_hosted_search_with_default_identity(monkeypatch):
    module = load_module()
    fake_urlopen = FakeUrlopen()
    module.set_urlopen_for_tests(fake_urlopen)
    monkeypatch.setenv("MEM0_MODE", "self_hosted")
    monkeypatch.setenv("MEM0_BASE_URL", "http://mem0.local/")
    monkeypatch.setenv("MEM0_API_KEY", "test-key")
    monkeypatch.setenv("MEM0_USER_ID", "saqeb")
    monkeypatch.setenv("MEM0_AGENT_ID", "codex")

    response = call_tool(
        module,
        "search_memories",
        {"query": "project facts", "top_k": 8, "filters": {"metadata": {"repo": "home-mon"}}},
    )

    assert response["result"]["isError"] is False
    assert fake_urlopen.calls == [
        {
            "url": "http://mem0.local/search",
            "method": "POST",
            "headers": {"X-api-key": "test-key", "Content-type": "application/json"},
            "body": {
                "query": "project facts",
                "filters": {"user_id": "saqeb", "agent_id": "codex", "repo": "home-mon"},
                "top_k": 8,
            },
            "timeout": 60,
        }
    ]


def test_add_memory_posts_message_and_keeps_app_id_in_metadata(monkeypatch):
    module = load_module()
    fake_urlopen = FakeUrlopen()
    module.set_urlopen_for_tests(fake_urlopen)
    monkeypatch.setenv("MEM0_MODE", "self_hosted")
    monkeypatch.setenv("MEM0_BASE_URL", "http://mem0.local")
    monkeypatch.setenv("MEM0_API_KEY", "test-key")
    monkeypatch.setenv("MEM0_USER_ID", "saqeb")
    monkeypatch.setenv("MEM0_AGENT_ID", "codex")
    monkeypatch.setenv("MEM0_APP_ID", "mem0-plugin")

    response = call_tool(
        module,
        "add_memory",
        {"text": "Stable project fact.", "metadata": {"repo": "mem0"}, "infer": False},
    )

    assert response["result"]["isError"] is False
    assert fake_urlopen.calls[0]["url"] == "http://mem0.local/memories"
    assert fake_urlopen.calls[0]["body"] == {
        "messages": [{"role": "user", "content": "Stable project fact."}],
        "user_id": "saqeb",
        "agent_id": "codex",
        "metadata": {"repo": "mem0", "app_id": "mem0-plugin"},
        "infer": False,
    }


def test_memory_and_entity_tools_map_to_self_hosted_rest_endpoints(monkeypatch):
    module = load_module()
    fake_urlopen = FakeUrlopen()
    module.set_urlopen_for_tests(fake_urlopen)
    monkeypatch.setenv("MEM0_MODE", "self_hosted")
    monkeypatch.setenv("MEM0_BASE_URL", "http://mem0.local")
    monkeypatch.setenv("MEM0_API_KEY", "test-key")
    monkeypatch.setenv("MEM0_USER_ID", "saqeb")

    call_tool(module, "get_memories", {"top_k": 3})
    call_tool(module, "get_memory", {"memory_id": "memory/id"})
    call_tool(module, "update_memory", {"memory_id": "memory/id", "text": "updated"})
    call_tool(module, "delete_memory", {"memory_id": "memory/id"})
    call_tool(module, "delete_all_memories", {"user_id": "saqeb"})
    call_tool(module, "list_entities", {})
    call_tool(module, "delete_entities", {"entity_type": "user", "entity_id": "saqeb"})

    assert [(call["method"], call["url"], call["body"]) for call in fake_urlopen.calls] == [
        ("GET", "http://mem0.local/memories?user_id=saqeb&top_k=3", None),
        ("GET", "http://mem0.local/memories/memory%2Fid", None),
        ("PUT", "http://mem0.local/memories/memory%2Fid", {"text": "updated"}),
        ("DELETE", "http://mem0.local/memories/memory%2Fid", None),
        ("DELETE", "http://mem0.local/memories?user_id=saqeb", None),
        ("GET", "http://mem0.local/entities", None),
        ("DELETE", "http://mem0.local/entities/user/saqeb", None),
    ]


def test_codex_mcp_manifest_uses_local_stdio_bridge():
    plugin_manifest = json.loads((PLUGIN_ROOT / ".codex-plugin" / "plugin.json").read_text())
    assert plugin_manifest["mcpServers"] == "./.mcp.json"
    assert "hooks" not in plugin_manifest

    manifest = json.loads((PLUGIN_ROOT / ".mcp.json").read_text())

    server = manifest["mcpServers"]["mem0"]
    assert server["command"] == "python3"
    assert server["args"] == ["./scripts/mem0_mcp_server.py"]
    assert server["cwd"] == "."
    assert server["env"]["MEM0_MODE"] == "${MEM0_MODE:-self_hosted}"
    assert server["env"]["MEM0_BASE_URL"] == "${MEM0_BASE_URL}"
    assert server["env"]["MEM0_API_KEY"] == "${MEM0_API_KEY}"
    assert "mcp.mem0.ai" not in json.dumps(manifest)

    codex_mcp_manifest = json.loads((PLUGIN_ROOT / ".codex-mcp.json").read_text())
    assert codex_mcp_manifest == manifest
