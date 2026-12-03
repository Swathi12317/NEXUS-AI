"""SQLite persistence (mock helpdesk queue)."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

COLUMNS = [
    "ticket_id", "created_at", "ingested_at", "customer_name", "customer_email", "customer_tier", "channel",
    "message", "message_hash", "sentiment_label", "sentiment_score", "sentiment_method", "sentiment_confidence",
    "urgency", "urgency_indicators", "category", "department", "department_reason", "original_priority",
    "final_priority", "vip_elevated", "priority_explanation", "signals", "decision_certainty", "needs_review",
    "review_reasons", "data_notes", "status", "duplicate_of", "related_to", "duplicate_info", "sla_minutes",
    "sla_due_at", "first_response_at", "acknowledgement", "ack_status",
]
JSON_COLUMNS = {"urgency_indicators", "priority_explanation", "signals", "review_reasons", "data_notes", "duplicate_info"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    ticket_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    ingested_at TEXT NOT NULL,
    customer_name TEXT,
    customer_email TEXT,
    customer_tier TEXT NOT NULL,
    channel TEXT NOT NULL,
    message TEXT NOT NULL,
    message_hash TEXT NOT NULL,
    sentiment_label TEXT,
    sentiment_score REAL,
    sentiment_method TEXT,
    sentiment_confidence REAL,
    urgency TEXT,
    urgency_indicators TEXT,
    category TEXT,
    department TEXT,
    department_reason TEXT,
    original_priority TEXT,
    final_priority TEXT,
    vip_elevated INTEGER DEFAULT 0,
    priority_explanation TEXT,
    signals TEXT,
    decision_certainty TEXT,
    needs_review INTEGER DEFAULT 0,
    review_reasons TEXT,
    data_notes TEXT,
    status TEXT NOT NULL,
    duplicate_of TEXT,
    related_to TEXT,
    duplicate_info TEXT,
    sla_minutes INTEGER,
    sla_due_at TEXT,
    first_response_at TEXT,
    acknowledgement TEXT,
    ack_status TEXT
);
CREATE INDEX IF NOT EXISTS idx_tickets_email ON tickets(customer_email);
CREATE INDEX IF NOT EXISTS idx_tickets_created ON tickets(created_at);
-- Sidecar table: keeps acknowledgement simulation separate from original ticket records.
CREATE TABLE IF NOT EXISTS acknowledgement_outbox (
    outbox_id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id TEXT NOT NULL,
    recipient TEXT,
    channel TEXT NOT NULL,
    message TEXT NOT NULL,
    delivery_mode TEXT NOT NULL DEFAULT 'mock',
    delivery_status TEXT NOT NULL DEFAULT 'simulated_queued',
    created_at TEXT NOT NULL,
    FOREIGN KEY(ticket_id) REFERENCES tickets(ticket_id)
);
CREATE INDEX IF NOT EXISTS idx_ack_outbox_ticket ON acknowledgement_outbox(ticket_id);
CREATE TABLE IF NOT EXISTS ingested_email_messages (
    message_id TEXT PRIMARY KEY,
    ticket_id TEXT NOT NULL,
    ingested_at TEXT NOT NULL,
    FOREIGN KEY(ticket_id) REFERENCES tickets(ticket_id)
);

"""

STATUS_PENDING = "Pending"
STATUS_IN_PROGRESS = "In Progress"
STATUS_RESOLVED = "Resolved"
STATUS_DUPLICATE = "Duplicate (Linked)"
VALID_STATUSES = (STATUS_PENDING, STATUS_IN_PROGRESS, STATUS_RESOLVED)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


class TicketDB:
    def __init__(self, path: Optional[str] = None):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._keepalive: Optional[sqlite3.Connection] = None
        if self.path == ":memory:":  # one shared connection so the schema survives
            self._keepalive = sqlite3.connect(":memory:", check_same_thread=False)
            self._keepalive.row_factory = sqlite3.Row
        with self._conn() as c:
            c.executescript(SCHEMA)
            # Additive migration for databases created by v2.3.0.
            existing = {row[1] for row in c.execute("PRAGMA table_info(acknowledgement_outbox)").fetchall()}
            for name, declaration in (
                ("last_attempt_at", "TEXT"),
                ("attempt_count", "INTEGER NOT NULL DEFAULT 0"),
                ("last_error", "TEXT"),
            ):
                if name not in existing:
                    c.execute(f"ALTER TABLE acknowledgement_outbox ADD COLUMN {name} {declaration}")

    def _conn(self) -> sqlite3.Connection:
        if self._keepalive is not None:
            return self._keepalive
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        return conn

    @staticmethod
    def _decode(row: sqlite3.Row) -> dict:
        d = dict(row)
        for col in JSON_COLUMNS:
            if d.get(col):
                try:
                    d[col] = json.loads(d[col])
                except ValueError:
                    d[col] = []
            else:
                d[col] = []
        d["vip_elevated"] = bool(d.get("vip_elevated"))
        d["needs_review"] = bool(d.get("needs_review"))
        return d

    def insert(self, record: dict[str, Any]) -> None:
        values = []
        for col in COLUMNS:
            v = record.get(col)
            if col in JSON_COLUMNS:
                v = json.dumps(v if v is not None else [], ensure_ascii=False)
            elif isinstance(v, bool):
                v = int(v)
            values.append(v)
        sql = f"INSERT INTO tickets ({', '.join(COLUMNS)}) VALUES ({', '.join('?' * len(COLUMNS))})"
        conn = self._conn()
        try:
            conn.execute(sql, values)
            conn.commit()
        finally:
            if self._keepalive is None:
                conn.close()

    def get(self, ticket_id: str) -> Optional[dict]:
        conn = self._conn()
        try:
            row = conn.execute("SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,)).fetchone()
        finally:
            if self._keepalive is None:
                conn.close()
        return self._decode(row) if row else None

    def list(self, limit: Optional[int] = None) -> list[dict]:
        sql = "SELECT * FROM tickets ORDER BY created_at DESC, ingested_at DESC"
        if limit:
            sql += f" LIMIT {int(limit)}"
        conn = self._conn()
        try:
            rows = conn.execute(sql).fetchall()
        finally:
            if self._keepalive is None:
                conn.close()
        return [self._decode(r) for r in rows]

    def find_candidates(self, email: str, start: datetime, end: datetime) -> list[dict]:
        """Original (non-duplicate) tickets from the same email inside [start, end]."""
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT * FROM tickets WHERE customer_email = ? AND duplicate_of IS NULL "
                "AND created_at >= ? AND created_at <= ? ORDER BY created_at ASC",
                (email.lower(), iso(start), iso(end)),
            ).fetchall()
        finally:
            if self._keepalive is None:
                conn.close()
        return [self._decode(r) for r in rows]

    def update_status(self, ticket_id: str, status: str, first_response_at: Optional[str]) -> None:
        conn = self._conn()
        try:
            if first_response_at:
                conn.execute(
                    "UPDATE tickets SET status = ?, first_response_at = COALESCE(first_response_at, ?) WHERE ticket_id = ?",
                    (status, first_response_at, ticket_id),
                )
            else:
                conn.execute("UPDATE tickets SET status = ? WHERE ticket_id = ?", (status, ticket_id))
            conn.commit()
        finally:
            if self._keepalive is None:
                conn.close()


    def enqueue_acknowledgement(self, ticket: dict[str, Any], delivery: Optional[dict] = None) -> dict:
        """Persist the acknowledgement and its actual/mock delivery result."""
        created = ticket.get("ingested_at") or iso(datetime.now(timezone.utc))
        delivery = delivery or {"delivery_mode": "mock", "delivery_status": "simulated_queued", "error": None}
        conn = self._conn()
        try:
            cur = conn.execute(
                """INSERT INTO acknowledgement_outbox
                   (ticket_id, recipient, channel, message, delivery_mode, delivery_status,
                    created_at, last_attempt_at, attempt_count, last_error)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (ticket["ticket_id"], ticket.get("customer_email"), ticket.get("channel", "Web Form"),
                 ticket.get("acknowledgement", ""), delivery["delivery_mode"], delivery["delivery_status"],
                 created, created if delivery["delivery_mode"] == "smtp" else None,
                 1 if delivery["delivery_mode"] == "smtp" else 0, delivery.get("error")),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM acknowledgement_outbox WHERE outbox_id = ?", (cur.lastrowid,)).fetchone()
            return dict(row)
        finally:
            if self._keepalive is None:
                conn.close()

    def update_acknowledgement_delivery(self, ticket_id: str, delivery: dict) -> Optional[dict]:
        conn = self._conn()
        try:
            conn.execute(
                """UPDATE acknowledgement_outbox
                   SET delivery_mode=?, delivery_status=?, last_attempt_at=?,
                       attempt_count=attempt_count+1, last_error=?
                   WHERE outbox_id=(SELECT outbox_id FROM acknowledgement_outbox
                                    WHERE ticket_id=? ORDER BY outbox_id DESC LIMIT 1)""",
                (delivery["delivery_mode"], delivery["delivery_status"],
                 iso(datetime.now(timezone.utc)), delivery.get("error"), ticket_id),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM acknowledgement_outbox WHERE ticket_id=? ORDER BY outbox_id DESC LIMIT 1",
                (ticket_id,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            if self._keepalive is None:
                conn.close()

    def list_acknowledgements(self, limit: int = 100) -> list[dict]:
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT * FROM acknowledgement_outbox ORDER BY outbox_id DESC LIMIT ?",
                (max(1, min(int(limit), 1000)),),
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            if self._keepalive is None:
                conn.close()

    def get_acknowledgement(self, ticket_id: str) -> Optional[dict]:
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT * FROM acknowledgement_outbox WHERE ticket_id = ? ORDER BY outbox_id DESC LIMIT 1",
                (ticket_id,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            if self._keepalive is None:
                conn.close()

    def email_message_seen(self, message_id: str) -> bool:
        conn = self._conn()
        try:
            return conn.execute(
                "SELECT 1 FROM ingested_email_messages WHERE message_id=?", (message_id,)
            ).fetchone() is not None
        finally:
            if self._keepalive is None:
                conn.close()

    def record_email_message(self, message_id: str, ticket_id: str) -> None:
        conn = self._conn()
        try:
            conn.execute(
                "INSERT OR IGNORE INTO ingested_email_messages(message_id, ticket_id, ingested_at) VALUES (?, ?, ?)",
                (message_id, ticket_id, iso(datetime.now(timezone.utc))),
            )
            conn.commit()
        finally:
            if self._keepalive is None:
                conn.close()

    def update_ack_status(self, ticket_id: str, status: str) -> None:
        conn = self._conn()
        try:
            conn.execute("UPDATE tickets SET ack_status=? WHERE ticket_id=?", (status, ticket_id))
            conn.commit()
        finally:
            if self._keepalive is None:
                conn.close()

    def clear(self) -> int:
        conn = self._conn()
        try:
            n = conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
            conn.execute("DELETE FROM acknowledgement_outbox")
            conn.execute("DELETE FROM ingested_email_messages")
            conn.execute("DELETE FROM tickets")
            conn.commit()
        finally:
            if self._keepalive is None:
                conn.close()
        return n
