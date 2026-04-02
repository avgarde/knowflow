"""SQLite-backed metadata store and JSONL event log."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel

from flowscope.storage.base import AppendOnlyEventLog, MetadataStore


def utc_now_iso() -> str:
    """Return a UTC timestamp in ISO-8601 format."""

    return datetime.now(tz=UTC).isoformat()


class SQLiteMetadataStore(MetadataStore):
    """SQLite store for serialized records, indexed by namespace and ID."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def put(self, namespace: str, record_id: str, payload_json: str) -> None:
        """Insert or replace a serialized metadata record."""

        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                """
                INSERT INTO records(namespace, record_id, payload_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(namespace, record_id) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at
                """,
                (namespace, record_id, payload_json, utc_now_iso(), utc_now_iso()),
            )
            connection.commit()

    def get(self, namespace: str, record_id: str) -> str | None:
        """Load a serialized record by namespace and ID."""

        with sqlite3.connect(self.db_path) as connection:
            row = connection.execute(
                "SELECT payload_json FROM records WHERE namespace = ? AND record_id = ?",
                (namespace, record_id),
            ).fetchone()
        if row is None:
            return None
        return str(row[0])

    def list(self, namespace: str) -> list[str]:
        """List serialized records for a namespace ordered by insertion."""

        with sqlite3.connect(self.db_path) as connection:
            rows = connection.execute(
                """
                SELECT payload_json
                FROM records
                WHERE namespace = ?
                ORDER BY created_at ASC, record_id ASC
                """,
                (namespace,),
            ).fetchall()
        return [str(row[0]) for row in rows]

    def _initialize(self) -> None:
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS records(
                    namespace TEXT NOT NULL,
                    record_id TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(namespace, record_id)
                )
                """
            )
            connection.commit()


class JsonlEventLog(AppendOnlyEventLog):
    """Append-only JSONL log for replayable runtime events."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch(exist_ok=True)

    def append(self, event_type: str, payload: BaseModel | dict[str, object]) -> int:
        """Append an event and return its sequence number."""

        payload_data: dict[str, object]
        if isinstance(payload, BaseModel):
            payload_data = payload.model_dump(mode="json")
        else:
            payload_data = payload

        entry = {
            "sequence": len(self.read_all()) + 1,
            "event_type": event_type,
            "timestamp": utc_now_iso(),
            "payload": payload_data,
        }
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, sort_keys=True))
            handle.write("\n")
        return int(entry["sequence"])

    def read_all(self) -> list[dict[str, object]]:
        """Read all persisted events in insertion order."""

        events: list[dict[str, object]] = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                events.append(json.loads(line))
        return events
