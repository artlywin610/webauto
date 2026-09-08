"""Persistent local semantic memory, backed by ChromaDB."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


class MemoryError(RuntimeError):
    """A user-facing failure while reading or writing local semantic memory."""


class MemoryStore:
    """Store user-approved facts locally and retrieve them by semantic similarity."""

    def __init__(self, path: Path | str, collection_name: str, client=None) -> None:
        try:
            if client is None:
                import chromadb

                client = chromadb.PersistentClient(path=str(path))
            self.collection = client.get_or_create_collection(name=collection_name)
        except Exception as exc:
            raise MemoryError(
                "Cannot initialize local ChromaDB memory. Run: pip install -r requirements.txt"
            ) from exc

    def save(self, fact: str) -> str:
        """Embed and persist one concise fact, returning its editable identifier."""
        if not fact.strip():
            raise MemoryError("Memory facts cannot be empty.")
        memory_id = str(uuid4())
        self.collection.add(
            ids=[memory_id],
            documents=[fact.strip()],
            metadatas=[{"created_at": datetime.now(timezone.utc).isoformat()}],
        )
        return memory_id

    def recall(self, query: str, limit: int = 5) -> list[dict[str, str]]:
        """Return the most semantically relevant local facts for a query."""
        if not query.strip():
            return []
        results = self.collection.query(query_texts=[query], n_results=limit)
        return [
            {"id": memory_id, "fact": document}
            for memory_id, document in zip(results.get("ids", [[]])[0], results.get("documents", [[]])[0])
        ]

    def list_all(self) -> list[dict[str, str]]:
        """List all remembered facts for user review, oldest first."""
        results = self.collection.get(include=["documents", "metadatas"])
        entries = [
            {
                "id": memory_id,
                "fact": document,
                "created_at": metadata.get("created_at", ""),
            }
            for memory_id, document, metadata in zip(
                results.get("ids", []), results.get("documents", []), results.get("metadatas", [])
            )
        ]
        return sorted(entries, key=lambda entry: entry["created_at"])

    def edit(self, memory_id: str, fact: str) -> None:
        """Replace a remembered fact while retaining its identifier."""
        if not fact.strip():
            raise MemoryError("Memory facts cannot be empty.")
        self.collection.update(ids=[memory_id], documents=[fact.strip()])

    def delete(self, memory_id: str) -> None:
        """Delete one selected fact from the local vector store."""
        self.collection.delete(ids=[memory_id])
