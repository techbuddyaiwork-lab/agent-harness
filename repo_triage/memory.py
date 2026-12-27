"""Optional, local-only run memory backed by SQLite."""

import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from repo_triage.models import RunState

MAX_MEMORY_ITEMS = 10
MAX_STORED_DIAGNOSIS_CHARS = 4_000


@dataclass(frozen=True)
class MemoryEntry:
    created_at: str
    check_name: str
    status: str
    retries_used: int
    diagnosis: str
    changed_files: tuple[str, ...]
    approved: bool

    def as_prompt_data(self) -> dict[str, object]:
        return {
            "date": self.created_at,
            "check": self.check_name,
            "outcome": self.status,
            "approved": self.approved,
            "diagnosis": self.diagnosis,
        }


class LocalMemory:
    def __init__(self, repository_root: Path) -> None:
        self.directory = repository_root / ".repo-triage"
        self.database = self.directory / "memory.sqlite3"

    def _connect(self) -> sqlite3.Connection:
        self.directory.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.database)
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS run_memory (
                id INTEGER PRIMARY KEY,
                created_at TEXT NOT NULL,
                check_name TEXT NOT NULL,
                status TEXT NOT NULL,
                retries_used INTEGER NOT NULL,
                diagnosis TEXT NOT NULL,
                changed_files TEXT NOT NULL,
                approved INTEGER NOT NULL
            )
            """
        )
        return connection

    def record_run(self, check_name: str, state: RunState) -> None:
        changed_files = json.dumps(state.changed_files, ensure_ascii=False)
        with closing(self._connect()) as connection, connection:
            connection.execute(
                """
                INSERT INTO run_memory (
                    created_at, check_name, status, retries_used,
                    diagnosis, changed_files, approved
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    datetime.now(timezone.utc).isoformat(),
                    check_name,
                    state.status,
                    state.retries_used,
                    state.diagnosis[:MAX_STORED_DIAGNOSIS_CHARS],
                    changed_files,
                    int(bool(state.changed_files)),
                ),
            )
            connection.execute(
                """
                DELETE FROM run_memory
                WHERE id NOT IN (
                    SELECT id FROM run_memory ORDER BY id DESC LIMIT ?
                )
                """,
                (MAX_MEMORY_ITEMS,),
            )

    def recent(self, limit: int = 5) -> list[MemoryEntry]:
        if not 1 <= limit <= MAX_MEMORY_ITEMS:
            raise ValueError(f"Memory limit must be between 1 and {MAX_MEMORY_ITEMS}.")
        if not self.database.exists():
            return []
        with closing(self._connect()) as connection, connection:
            rows = connection.execute(
                """
                SELECT created_at, check_name, status, retries_used,
                       diagnosis, changed_files, approved
                FROM run_memory ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            MemoryEntry(
                created_at=row[0],
                check_name=row[1],
                status=row[2],
                retries_used=row[3],
                diagnosis=row[4],
                changed_files=tuple(json.loads(row[5])),
                approved=bool(row[6]),
            )
            for row in rows
        ]

    def clear(self) -> int:
        if not self.database.exists():
            return 0
        with closing(self._connect()) as connection, connection:
            cursor = connection.execute("DELETE FROM run_memory")
            return cursor.rowcount
