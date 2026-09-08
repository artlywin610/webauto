"""An end-to-end reference workflow showing safe multi-step tool composition."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from jarvis.core.memory import MemoryStore
from jarvis.core.permissions import PermissionManager
from jarvis.tools.desktop import control_app, open_app
from jarvis.tools.memory import save_memory
from jarvis.tools.web import web_search


class WorkflowError(RuntimeError):
    """Raised when a multi-step workflow cannot safely continue."""


def research_remember_and_open(
    query: str,
    *,
    app_name: str,
    permission_manager: PermissionManager,
    memory_store: MemoryStore,
    search: Callable[..., list[dict[str, str]]] = web_search,
    save: Callable[..., str] = save_memory,
    open_application: Callable[..., dict[str, str]] = open_app,
    control_application: Callable[..., dict[str, str]] = control_app,
) -> dict[str, Any]:
    """Research a topic, save the top result, then open and populate an app.

    This deliberately composes the same public tools that the future model-led
    agent loop uses. Each tool enforces its own permission tier, so this
    orchestration cannot bypass Tier 2 memory writes or desktop input.
    """
    results = search(query, permission_manager=permission_manager)
    if not results:
        raise WorkflowError(f"No web results found for '{query}'; nothing will be saved or typed.")

    top_result = results[0]
    fact = f"Research result for {query}: {top_result['title']} — {top_result['snippet']} ({top_result['url']})"
    memory_id = save(fact, permission_manager=permission_manager, memory_store=memory_store)
    launch = open_application(app_name, permission_manager=permission_manager)
    control = control_application(
        app_name,
        "type",
        f"{top_result['title']}: {top_result['url']}",
        permission_manager=permission_manager,
    )
    return {"result": top_result, "memory_id": memory_id, "launch": launch, "control": control}
