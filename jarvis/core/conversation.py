"""Local SQLite storage for complete short-term conversation history."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import sqlite3

from jarvis.core.config import REPOSITORY_ROOT


class ConversationStore:
    """Append and retrieve conversations without any cloud service."""

    def __init__(self, database_path: Path | str = REPOSITORY_ROOT / "data" / "conversations.db") -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS conversation_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                session_id TEXT NOT NULL
                )"""
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.database_path)

    def append(self, role: str, content: str, session_id: str) -> None:
        """Persist one complete message with an explicit UTC timestamp."""
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO conversation_history (timestamp, role, content, session_id) VALUES (?, ?, ?, ?)",
                (datetime.now(timezone.utc).isoformat(), role, content, session_id),
            )

    def history(self, session_id: str) -> list[dict[str, str]]:
        """Return chronological messages for a session."""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT timestamp, role, content, session_id FROM conversation_history WHERE session_id = ? ORDER BY id",
                (session_id,),
            ).fetchall()
        return [
            {"timestamp": timestamp, "role": role, "content": content, "session_id": stored_session}
            for timestamp, role, content, stored_session in rows
        ]
