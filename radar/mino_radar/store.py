"""Local SQLite inbox and state ledger for mino-radar."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import threading
from typing import Any

ACTION_STATUSES = frozenset({"pending_confirm", "recorded", "dispatched", "ignored", "dismissed"})

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS radar_inbox (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL UNIQUE,
    message_id TEXT NOT NULL UNIQUE,
    rule_id TEXT NOT NULL DEFAULT '',
    project_id TEXT NOT NULL DEFAULT '',
    chat_id TEXT NOT NULL DEFAULT '',
    thread_id TEXT NOT NULL DEFAULT '',
    sender_id TEXT NOT NULL DEFAULT '',
    sender_name TEXT NOT NULL DEFAULT '',
    sender_role TEXT NOT NULL DEFAULT '',
    sender_type TEXT NOT NULL DEFAULT '',
    raw_text TEXT NOT NULL DEFAULT '',
    urls_json TEXT NOT NULL DEFAULT '[]',
    triage_json TEXT NOT NULL DEFAULT '{}',
    action_status TEXT NOT NULL DEFAULT 'pending_confirm',
    linked_requirement_uid TEXT NOT NULL DEFAULT '',
    linked_run_id TEXT NOT NULL DEFAULT '',
    error_message TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_radar_inbox_chat_id ON radar_inbox(chat_id, id DESC);
CREATE INDEX IF NOT EXISTS idx_radar_inbox_status_id ON radar_inbox(action_status, id DESC);

CREATE TABLE IF NOT EXISTS radar_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);
"""


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _json_loads(raw: Any, fallback: Any) -> Any:
    if not isinstance(raw, str) or not raw.strip():
        return fallback
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, type(fallback)) else fallback
    except json.JSONDecodeError:
        return fallback


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["urls"] = _json_loads(data.get("urls_json"), [])
    data["triage"] = _json_loads(data.get("triage_json"), {})
    return data


class RadarStore:
    """Thread-safe local SQLite store keeping raw Feishu messages on the user's machine."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path).expanduser()
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False, timeout=15.0)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            if str(self.db_path) != ":memory:":
                self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA busy_timeout=5000")
            self._conn.executescript(_SCHEMA_SQL)
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> "RadarStore":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def get_by_event_or_message(self, event_id: str, message_id: str) -> dict[str, Any] | None:
        eid = str(event_id or "").strip()
        mid = str(message_id or "").strip()
        if not eid and not mid:
            return None
        clauses: list[str] = []
        params: list[str] = []
        if eid:
            clauses.append("event_id = ?")
            params.append(eid)
        if mid:
            clauses.append("message_id = ?")
            params.append(mid)
        sql = f"SELECT * FROM radar_inbox WHERE {' OR '.join(clauses)} LIMIT 1"
        with self._lock:
            row = self._conn.execute(sql, params).fetchone()
        return _row_to_dict(row) if row is not None else None

    def insert_event_idempotent(
        self,
        *,
        event_id: str,
        message_id: str,
        rule_id: str = "",
        project_id: str = "",
        chat_id: str = "",
        thread_id: str = "",
        sender_id: str = "",
        sender_name: str = "",
        sender_role: str = "",
        sender_type: str = "",
        raw_text: str = "",
        urls: list[str] | None = None,
        triage: dict[str, Any] | None = None,
        action_status: str = "pending_confirm",
        linked_requirement_uid: str = "",
        linked_run_id: str = "",
        error_message: str = "",
    ) -> tuple[dict[str, Any], bool]:
        if action_status not in ACTION_STATUSES:
            raise ValueError(f"Invalid action_status: {action_status!r}")
        eid = str(event_id or "").strip()
        mid = str(message_id or "").strip()
        if not eid and not mid:
            raise ValueError("Either event_id or message_id is required")
        if not eid:
            eid = f"msg:{mid}"
        if not mid:
            mid = f"evt:{eid}"

        now = _utc_now()
        with self._lock:
            existing = self.get_by_event_or_message(eid, mid)
            if existing is not None:
                return existing, False
            try:
                cur = self._conn.execute(
                    """
                    INSERT INTO radar_inbox (
                        event_id, message_id, rule_id, project_id, chat_id, thread_id,
                        sender_id, sender_name, sender_role, sender_type, raw_text,
                        urls_json, triage_json, action_status,
                        linked_requirement_uid, linked_run_id, error_message,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        eid,
                        mid,
                        str(rule_id or "").strip(),
                        str(project_id or "").strip(),
                        str(chat_id or "").strip(),
                        str(thread_id or "").strip(),
                        str(sender_id or "").strip(),
                        str(sender_name or "").strip(),
                        str(sender_role or "").strip(),
                        str(sender_type or "").strip(),
                        str(raw_text or ""),
                        _json_dumps(list(urls or [])),
                        _json_dumps(dict(triage or {})),
                        action_status,
                        str(linked_requirement_uid or "").strip(),
                        str(linked_run_id or "").strip(),
                        str(error_message or "").strip(),
                        now,
                        now,
                    ),
                )
                self._conn.commit()
                row = self._conn.execute(
                    "SELECT * FROM radar_inbox WHERE id = ?",
                    (cur.lastrowid,),
                ).fetchone()
                return _row_to_dict(row), True
            except sqlite3.IntegrityError:
                self._conn.rollback()
                existing = self.get_by_event_or_message(eid, mid)
                if existing is not None:
                    return existing, False
                raise

    def list_inbox(
        self,
        *,
        status: str | None = None,
        chat_id: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            st = str(status).strip()
            if st not in ACTION_STATUSES:
                raise ValueError(f"Invalid action_status filter: {st!r}")
            clauses.append("action_status = ?")
            params.append(st)
        if chat_id:
            clauses.append("chat_id = ?")
            params.append(str(chat_id).strip())
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        lim = max(1, min(int(limit or 50), 500))
        sql = f"SELECT * FROM radar_inbox {where} ORDER BY id DESC LIMIT ?"
        params.append(lim)
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [_row_to_dict(row) for row in rows]

    def get_event(self, inbox_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM radar_inbox WHERE id = ?",
                (int(inbox_id),),
            ).fetchone()
        return _row_to_dict(row) if row is not None else None

    def update_event(self, inbox_id: int, **fields: Any) -> dict[str, Any] | None:
        allowed_direct = {
            "rule_id",
            "project_id",
            "sender_name",
            "sender_role",
            "action_status",
            "linked_requirement_uid",
            "linked_run_id",
            "error_message",
            "urls_json",
            "triage_json",
        }
        updates: dict[str, Any] = {}
        for key, value in fields.items():
            if key == "triage":
                updates["triage_json"] = _json_dumps(dict(value or {}))
            elif key == "urls":
                updates["urls_json"] = _json_dumps(list(value or []))
            elif key in allowed_direct:
                if key == "action_status" and value not in ACTION_STATUSES:
                    raise ValueError(f"Invalid action_status: {value!r}")
                updates[key] = "" if value is None else str(value)
            else:
                raise ValueError(f"Unsupported update field: {key!r}")

        if not updates:
            return self.get_event(inbox_id)

        updates["updated_at"] = _utc_now()
        assignments = ", ".join(f"{col} = ?" for col in updates)
        params = list(updates.values()) + [int(inbox_id)]
        with self._lock:
            self._conn.execute(f"UPDATE radar_inbox SET {assignments} WHERE id = ?", params)
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM radar_inbox WHERE id = ?",
                (int(inbox_id),),
            ).fetchone()
        return _row_to_dict(row) if row is not None else None

    def recent_chat_context(
        self,
        chat_id: str,
        limit: int = 5,
        *,
        exclude_id: int | None = None,
    ) -> list[dict[str, Any]]:
        cid = str(chat_id or "").strip()
        if not cid:
            return []
        lim = max(1, min(int(limit or 5), 50))
        with self._lock:
            if exclude_id is not None:
                rows = self._conn.execute(
                    """
                    SELECT * FROM radar_inbox
                    WHERE chat_id = ? AND id != ? AND action_status != 'ignored'
                    ORDER BY id DESC LIMIT ?
                    """,
                    (cid, int(exclude_id), lim),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    """
                    SELECT * FROM radar_inbox
                    WHERE chat_id = ? AND action_status != 'ignored'
                    ORDER BY id DESC LIMIT ?
                    """,
                    (cid, lim),
                ).fetchall()
        # Return chronologically (oldest -> newest)
        return [_row_to_dict(row) for row in reversed(rows)]

    def get_state(self, key: str, default: str = "") -> str:
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM radar_state WHERE key = ?",
                (str(key),),
            ).fetchone()
        return str(row["value"]) if row is not None else default

    def set_state(self, key: str, value: str) -> None:
        now = _utc_now()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO radar_state (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (str(key), str(value), now),
            )
            self._conn.commit()

    def count_inbox(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) AS cnt FROM radar_inbox").fetchone()
        return int(row["cnt"]) if row is not None else 0

    def check_writable(self) -> dict[str, Any]:
        try:
            self.set_state("_health_check", _utc_now())
            return {"path": str(self.db_path), "writable": True, "inbox_count": self.count_inbox()}
        except sqlite3.Error as exc:
            return {"path": str(self.db_path), "writable": False, "error": str(exc)}
