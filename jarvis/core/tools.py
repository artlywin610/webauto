"""Schemas and safe dispatch for native Ollama tool calls."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable

from jarvis.core.memory import MemoryStore
from jarvis.core.permissions import PermissionDenied, PermissionManager
from jarvis.tools.desktop import control_app, open_app, read_screen
from jarvis.tools.memory import recall_memory, save_memory
from jarvis.tools.web import fetch_page, web_search


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[..., Any]

    def ollama_schema(self) -> dict[str, Any]:
        return {"type": "function", "function": {"name": self.name, "description": self.description, "parameters": self.parameters}}


class ToolRegistry:
    """Expose only explicitly registered permission-decorated tools to the LLM."""

    def __init__(self, permission_manager: PermissionManager, memory_store: MemoryStore) -> None:
        self.permission_manager = permission_manager
        self.memory_store = memory_store
        self._tools = {
            "web_search": ToolDefinition("web_search", "Search the web for current information.", _params({"query": {"type": "string"}}, ["query"]), web_search),
            "fetch_page": ToolDefinition("fetch_page", "Read a specific web page as clean text.", _params({"url": {"type": "string"}}, ["url"]), fetch_page),
            "save_memory": ToolDefinition("save_memory", "Save a useful personal fact after user confirmation.", _params({"fact": {"type": "string"}}, ["fact"]), save_memory),
            "recall_memory": ToolDefinition("recall_memory", "Find relevant saved personal facts.", _params({"query": {"type": "string"}}, ["query"]), recall_memory),
            "open_app": ToolDefinition("open_app", "Open a registered desktop application.", _params({"app_name": {"type": "string"}}, ["app_name"]), open_app),
            "control_app": ToolDefinition("control_app", "Type, press, hotkey, or click in an open registered application.", _params({"app_name": {"type": "string"}, "action": {"type": "string", "enum": ["type", "press", "hotkey", "click"]}, "target": {"type": "string"}}, ["app_name", "action", "target"]), control_app),
            "read_screen": ToolDefinition("read_screen", "Read visible screen text with local OCR.", _params({}, []), read_screen),
        }

    def schemas(self) -> list[dict[str, Any]]:
        return [tool.ollama_schema() for tool in self._tools.values()]

    def execute(self, name: str, arguments: Any) -> str:
        """Execute one allowed schema with injected safety dependencies."""
        tool = self._tools.get(name)
        if tool is None:
            return json.dumps({"error": f"Unknown tool: {name}"})
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except json.JSONDecodeError:
                return json.dumps({"error": f"Invalid JSON arguments for {name}"})
        if not isinstance(arguments, dict):
            return json.dumps({"error": f"Arguments for {name} must be an object"})
        try:
            dependencies: dict[str, Any] = {"permission_manager": self.permission_manager}
            if name in {"save_memory", "recall_memory"}:
                dependencies["memory_store"] = self.memory_store
            result = tool.handler(**arguments, **dependencies)
            return json.dumps({"ok": True, "result": result}, default=str)
        except PermissionDenied as exc:
            # The model must see a structured denial and decide how to respond;
            # never convert a rejected action into a crash or a successful call.
            return json.dumps({"error": "permission_denied", "reason": str(exc)})
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)})


def _params(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": required}
