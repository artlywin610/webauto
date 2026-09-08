"""Small, testable adapter around Ollama's local chat API."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from jarvis.core.config import LLMSettings, load_llm_settings


class LLMError(RuntimeError):
    """A user-facing error from the local LLM layer."""


TokenHandler = Callable[[str], None]


@dataclass(frozen=True)
class LLMTurn:
    """One streamed Ollama response, including any native tool calls."""

    content: str
    tool_calls: list[dict[str, Any]]


def _message_content(chunk: Any) -> str:
    """Extract content from either Ollama's mapping or object response shape."""
    if isinstance(chunk, dict):
        return str(chunk.get("message", {}).get("content", ""))
    message = getattr(chunk, "message", None)
    return str(getattr(message, "content", "") or "")


def _tool_calls(chunk: Any) -> list[dict[str, Any]]:
    """Normalize Ollama mapping/object tool calls for the agent loop."""
    message = chunk.get("message", {}) if isinstance(chunk, dict) else getattr(chunk, "message", None)
    calls = message.get("tool_calls", []) if isinstance(message, dict) else getattr(message, "tool_calls", [])
    normalized: list[dict[str, Any]] = []
    for call in calls or []:
        function = call.get("function", {}) if isinstance(call, dict) else getattr(call, "function", None)
        name = function.get("name") if isinstance(function, dict) else getattr(function, "name", None)
        arguments = function.get("arguments", {}) if isinstance(function, dict) else getattr(function, "arguments", {})
        if name:
            normalized.append({"function": {"name": str(name), "arguments": arguments or {}}})
    return normalized


def _messages(prompt: str, context: str | list[dict[str, str]] | None) -> list[dict[str, str]]:
    """Convert the public context argument into Ollama chat messages."""
    if context is None:
        messages: list[dict[str, str]] = []
    elif isinstance(context, str):
        messages = [{"role": "system", "content": context}]
    else:
        messages = list(context)
    messages.append({"role": "user", "content": prompt})
    return messages


def _create_client(settings: LLMSettings) -> Any:
    try:
        from ollama import Client
    except ImportError as exc:
        raise LLMError("Ollama Python package is missing. Run: pip install -r requirements.txt") from exc
    return Client(host=settings.host, timeout=settings.request_timeout_seconds)


def query_llm(
    prompt: str,
    context: str | list[dict[str, str]] | None = None,
    tools: list[dict[str, Any]] | None = None,
    *,
    on_token: TokenHandler | None = None,
    settings: LLMSettings | None = None,
    client: Any | None = None,
) -> str:
    """Stream a local Ollama response and return its complete text.

    ``tools`` is forwarded to Ollama now so the same stable interface can power
    the Stage 3+ agent loop; this stage does not execute any tool calls.
    ``on_token`` lets a UI print chunks as they arrive without coupling the LLM
    layer to a terminal.
    """
    return query_llm_turn(
        prompt, context, tools, on_token=on_token, settings=settings, client=client
    ).content


def query_llm_turn(
    prompt: str,
    context: str | list[dict[str, Any]] | None = None,
    tools: list[dict[str, Any]] | None = None,
    *,
    on_token: TokenHandler | None = None,
    settings: LLMSettings | None = None,
    client: Any | None = None,
) -> LLMTurn:
    """Stream one Ollama turn and return both text and native tool calls."""
    active_settings = settings or load_llm_settings()
    active_client = client or _create_client(active_settings)
    request: dict[str, Any] = {
        "model": active_settings.model,
        "messages": _messages(prompt, context),
        "stream": True,
        "options": {"temperature": active_settings.temperature},
    }
    if tools:
        request["tools"] = tools

    try:
        response: Iterable[Any] = active_client.chat(**request)
        parts: list[str] = []
        calls: list[dict[str, Any]] = []
        for chunk in response:
            token = _message_content(chunk)
            if token:
                parts.append(token)
                if on_token:
                    on_token(token)
            calls.extend(_tool_calls(chunk))
        return LLMTurn("".join(parts), calls)
    except Exception as exc:
        error_text = str(exc).lower()
        if "not found" in error_text or "model" in error_text and "pull" in error_text:
            hint = f"Model '{active_settings.model}' is unavailable. Run: ollama pull {active_settings.model}"
        elif "connection" in error_text or "refused" in error_text or "connect" in error_text:
            hint = "Cannot reach Ollama. Start it with `ollama serve` and check llm.host in config/settings.yaml."
        else:
            hint = f"Ollama request failed: {exc}"
        raise LLMError(hint) from exc
