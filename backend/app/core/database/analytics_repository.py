"""Analytics events and private feedback ticket persistence repository."""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

from backend.app.core.database.transaction import read_connection, transaction


def _normalize_tid(tenant_id: Optional[str]) -> Optional[str]:
    if not tenant_id:
        return None
    tid = str(tenant_id).strip()
    if not tid:
        return None
    if tid in ("default_business", "nasta_ghar", "nasta-ghar"):
        return "default_business"
    return tid


class AnalyticsRepository:
    """Owns SQL operations for `analytics_events`, `preview_analytics_events`, and `private_tickets`."""

    def __init__(self, connect_fn: Callable[[], sqlite3.Connection]) -> None:
        self._connect = connect_fn
        self._dedup_cache: Dict[str, float] = {}

    def add_event(
        self,
        event: dict[str, Any],
        tenant_id: str | None = None,
        traffic_source: str = "customer",
    ) -> dict[str, Any]:
        raw_bid = tenant_id or event.get("metadata", {}).get("business_id") or event.get("business_id")
        resolved_tid = _normalize_tid(raw_bid)

        event_id = event.get("event_id") or str(uuid.uuid4())
        timestamp = event.get("timestamp") or time.time()
        session_id = event.get("session_id") or event.get("metadata", {}).get("session_id") or "anonymous"
        event_name = event.get("event_name") or "unknown"

        if not event.get("event_id"):
            dedup_window = 30.0
            dedup_key = f"{resolved_tid}:{session_id}:{event_name}"
            last_time = self._dedup_cache.get(dedup_key)
            if last_time is not None and abs(timestamp - last_time) < dedup_window:
                return {
                    "status": "deduplicated",
                    "is_duplicate": True,
                    "event_id": event_id,
                }

            self._dedup_cache[dedup_key] = timestamp
            if len(self._dedup_cache) > 2000:
                cutoff = timestamp - 120.0
                self._dedup_cache = {k: v for k, v in self._dedup_cache.items() if v > cutoff}

        event_to_store = dict(event)
        event_to_store["event_id"] = event_id
        event_to_store["timestamp"] = timestamp
        payload_str = json.dumps(event_to_store, ensure_ascii=False)

        with transaction(self._connect) as db:
            if traffic_source in ("preview", "internal_admin"):
                db.execute(
                    "INSERT OR IGNORE INTO preview_analytics_events(event_id, created_at, payload, tenant_id, traffic_source) VALUES (?, ?, ?, ?, ?)",
                    (event_id, timestamp, payload_str, resolved_tid, traffic_source),
                )
                if resolved_tid:
                    db.execute(
                        """
                        DELETE FROM preview_analytics_events WHERE event_id IN (
                            SELECT event_id FROM preview_analytics_events
                            WHERE tenant_id = ?
                            ORDER BY created_at DESC, rowid DESC
                            LIMIT -1 OFFSET 1000
                        )
                        """,
                        (resolved_tid,),
                    )
                return {"status": "recorded", "is_duplicate": False, "event_id": event_id}

            db.execute(
                "INSERT OR IGNORE INTO analytics_events(event_id, created_at, payload, tenant_id) VALUES (?, ?, ?, ?)",
                (event_id, timestamp, payload_str, resolved_tid),
            )
            if resolved_tid:
                db.execute(
                    """
                    DELETE FROM analytics_events WHERE event_id IN (
                        SELECT event_id FROM analytics_events
                        WHERE tenant_id = ?
                        ORDER BY created_at DESC, rowid DESC
                        LIMIT -1 OFFSET 2000
                    )
                    """,
                    (resolved_tid,),
                )

        return {"status": "recorded", "is_duplicate": False, "event_id": event_id}

    def list_events(self, business_id: str | None = None) -> list[dict[str, Any]]:
        tid = _normalize_tid(business_id)
        with read_connection(self._connect) as db:
            if tid:
                rows = db.execute(
                    """
                    SELECT payload FROM analytics_events
                    WHERE tenant_id = ?
                    ORDER BY created_at DESC, rowid DESC LIMIT 2000
                    """,
                    (tid,),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT payload FROM analytics_events ORDER BY created_at DESC, rowid DESC LIMIT 2000"
                ).fetchall()
        return [json.loads(row["payload"]) for row in reversed(rows)]

    def list_preview_events(self, business_id: str | None = None) -> list[dict[str, Any]]:
        """Retrieve segregated preview and internal admin events without customer metrics."""
        tid = _normalize_tid(business_id)
        with read_connection(self._connect) as db:
            if tid:
                rows = db.execute(
                    """
                    SELECT payload FROM preview_analytics_events
                    WHERE tenant_id = ?
                    ORDER BY created_at DESC, rowid DESC LIMIT 1000
                    """,
                    (tid,),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT payload FROM preview_analytics_events ORDER BY created_at DESC, rowid DESC LIMIT 1000"
                ).fetchall()
        return [json.loads(row["payload"]) for row in reversed(rows)]

    def add_ticket(self, ticket: dict[str, Any], tenant_id: str | None = None) -> None:
        raw_bid = tenant_id or ticket.get("business_id")
        resolved_tid = _normalize_tid(raw_bid)
        with transaction(self._connect) as db:
            db.execute(
                "INSERT INTO private_tickets(ticket_id, created_at, payload, tenant_id) VALUES (?, ?, ?, ?)",
                (ticket["ticket_id"], ticket["timestamp"], json.dumps(ticket, ensure_ascii=False), resolved_tid),
            )
            if resolved_tid:
                db.execute(
                    """
                    DELETE FROM private_tickets WHERE ticket_id IN (
                        SELECT ticket_id FROM private_tickets
                        WHERE tenant_id = ?
                        ORDER BY created_at DESC, rowid DESC
                        LIMIT -1 OFFSET 5000
                    )
                    """,
                    (resolved_tid,),
                )

    def list_tickets(self, business_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        tid = _normalize_tid(business_id)
        with read_connection(self._connect) as db:
            if tid:
                rows = db.execute(
                    """
                    SELECT payload FROM private_tickets
                    WHERE tenant_id = ?
                    ORDER BY created_at DESC, rowid DESC LIMIT ?
                    """,
                    (tid, limit),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT payload FROM private_tickets ORDER BY created_at DESC, rowid DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [json.loads(row["payload"]) for row in reversed(rows)]

    def ticket_count(self, business_id: str | None = None) -> int:
        tid = _normalize_tid(business_id)
        with read_connection(self._connect) as db:
            if tid:
                row = db.execute(
                    "SELECT COUNT(*) FROM private_tickets WHERE tenant_id = ?",
                    (tid,),
                ).fetchone()
                return int(row[0]) if row else 0
            return int(db.execute("SELECT COUNT(*) FROM private_tickets").fetchone()[0])

    def update_ticket_status(self, ticket_id: str, status: str, tenant_id: str | None = None) -> bool:
        tid = _normalize_tid(tenant_id)
        norm_status = status.strip().upper()
        if norm_status not in ("OPEN", "RESOLVED", "ESCALATED"):
            raise ValueError(f"Invalid ticket status: {status}")
        with transaction(self._connect) as db:
            if tid:
                row = db.execute(
                    "SELECT payload FROM private_tickets WHERE ticket_id = ? AND tenant_id = ?",
                    (ticket_id, tid),
                ).fetchone()
            else:
                row = db.execute(
                    "SELECT payload FROM private_tickets WHERE ticket_id = ?",
                    (ticket_id,),
                ).fetchone()

            if not row:
                return False

            data = json.loads(row["payload"])
            data["status"] = norm_status
            data["updated_at"] = time.time()
            new_payload = json.dumps(data, ensure_ascii=False)

            if tid:
                db.execute(
                    "UPDATE private_tickets SET payload = ? WHERE ticket_id = ? AND tenant_id = ?",
                    (new_payload, ticket_id, tid),
                )
            else:
                db.execute(
                    "UPDATE private_tickets SET payload = ? WHERE ticket_id = ?",
                    (new_payload, ticket_id),
                )
            return True
