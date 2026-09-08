"""Permission-protected tools for long-term personal memory."""

from __future__ import annotations

from jarvis.core.memory import MemoryStore
from jarvis.core.permissions import PermissionManager, PermissionTier, requires_permission


@requires_permission(
    tier=PermissionTier.ALWAYS_CONFIRM,
    description=lambda values: f"I want to save this personal memory: {values['fact']}",
)
def save_memory(fact: str, *, permission_manager: PermissionManager, memory_store: MemoryStore) -> str:
    """Save a user-approved fact into the persistent local vector store."""
    return memory_store.save(fact)


@requires_permission(
    tier=PermissionTier.READ_ONLY,
    description=lambda values: f"I want to recall relevant memories about: {values['query']}",
)
def recall_memory(
    query: str, *, permission_manager: PermissionManager, memory_store: MemoryStore, limit: int = 5
) -> list[dict[str, str]]:
    """Semantically search local memory without changing it."""
    return memory_store.recall(query, limit)


@requires_permission(
    tier=PermissionTier.ALWAYS_CONFIRM,
    description=lambda values: f"I want to edit memory {values['memory_id']}.",
)
def edit_memory(
    memory_id: str, fact: str, *, permission_manager: PermissionManager, memory_store: MemoryStore
) -> None:
    """Modify a stored memory only after a fresh Tier 2 confirmation."""
    memory_store.edit(memory_id, fact)


@requires_permission(
    tier=PermissionTier.ALWAYS_CONFIRM,
    description=lambda values: f"I want to delete memory {values['memory_id']}.",
)
def delete_memory(memory_id: str, *, permission_manager: PermissionManager, memory_store: MemoryStore) -> None:
    """Delete a stored memory only after a fresh Tier 2 confirmation."""
    memory_store.delete(memory_id)
