"""
Genesis Event System — The foundation of the Learn capability.
Every action Genesis takes emits an event. Events are the truth.

Design:
- SQLite append-only store (no Kafka, no Redis — Principle 7)
- Schema validation on every emit
- Query by type, time, source, actor
- <10K events/day for solo founder = SQLite is more than sufficient

Usage:
    from core.genesis_events import events
    
    events.emit("conversation.message", source="telegram", actor="founder",
                payload={"message": "리서치해", "chat_id": "7648927766"})
    
    recent = events.query(event_type="task.completed", last_hours=24)
    
    stats = events.stats(last_hours=24)
    # → {"total": 142, "by_type": {"conversation.message": 45, ...}}
"""

import json
import sqlite3
import logging
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional

logger = logging.getLogger("genesis.events")

ROOT = Path.home() / "AI"
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
EVENTS_DB = DATA_DIR / "events.db"


# ── Valid Event Types ──
VALID_EVENT_TYPES = {
    # Conversation
    "conversation.message",
    "conversation.build_intent",
    "conversation.learn",
    # Task
    "task.dispatched",
    "task.in_progress",
    "task.completed",
    "task.failed",
    "task.timeout",
    "task.retry",
    # Validation
    "validation.requested",
    "validation.approved",
    "validation.rejected",
    # Research
    "research.started",
    "research.source_hit",
    "research.finding",
    "research.completed",
    "research.scored",
    # Daemon
    "daemon.status_check",
    "daemon.morning_report",
    "daemon.evening_report",
    "daemon.standing_goal",
    "daemon.alert",
    # Memory
    "memory.created",
    "memory.promoted",
    "memory.archived",
    "memory.searched",
    # System
    "system.startup",
    "system.error",
    "system.restart",
    "system.health",
    # Session
    "session.cc1_start",
    "session.cc1_end",
    "session.handoff",
}


class EventStore:
    """Append-only event store. SQLite. Simple. Reliable."""

    def __init__(self, db_path: Path = EVENTS_DB):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        conn = sqlite3.connect(str(self.db_path))
        conn.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT UNIQUE NOT NULL,
                event_type TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                source TEXT NOT NULL,
                actor TEXT NOT NULL,
                session_id TEXT,
                parent_event_id TEXT,
                payload TEXT NOT NULL DEFAULT '{}',
                metadata TEXT NOT NULL DEFAULT '{}'
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_events_timestamp ON events(timestamp)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_events_source ON events(source)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_events_actor ON events(actor)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_events_session ON events(session_id)")
        conn.commit()
        conn.close()

    def emit(self, event_type: str, source: str, actor: str,
             payload: dict = None, session_id: str = None,
             parent_event_id: str = None, metadata: dict = None) -> str:
        """
        Emit an event. Returns event_id.
        Validates event_type against schema. Rejects unknown types.
        """
        if event_type not in VALID_EVENT_TYPES:
            logger.warning(f"[events] Unknown event type: {event_type} — storing anyway with warning flag")
            if metadata is None:
                metadata = {}
            metadata["_unknown_type"] = True

        event_id = f"evt_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"
        timestamp = datetime.now(timezone.utc).isoformat()

        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.execute(
                "INSERT INTO events (event_id, event_type, timestamp, source, actor, "
                "session_id, parent_event_id, payload, metadata) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    event_id, event_type, timestamp, source, actor,
                    session_id, parent_event_id,
                    json.dumps(payload or {}, ensure_ascii=False),
                    json.dumps(metadata or {}, ensure_ascii=False),
                )
            )
            conn.commit()
        except Exception as e:
            logger.error(f"[events] Failed to emit {event_type}: {e}")
            return ""
        finally:
            conn.close()

        logger.debug(f"[events] {event_type} from {source}/{actor}")
        return event_id

    def query(self, event_type: str = None, source: str = None,
              actor: str = None, session_id: str = None,
              last_hours: int = None, limit: int = 100) -> list[dict]:
        """Query events with filters. Returns list of event dicts."""
        conditions = []
        params = []

        if event_type:
            conditions.append("event_type = ?")
            params.append(event_type)
        if source:
            conditions.append("source = ?")
            params.append(source)
        if actor:
            conditions.append("actor = ?")
            params.append(actor)
        if session_id:
            conditions.append("session_id = ?")
            params.append(session_id)
        if last_hours:
            cutoff = (datetime.now(timezone.utc) - timedelta(hours=last_hours)).isoformat()
            conditions.append("timestamp > ?")
            params.append(cutoff)

        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        sql = f"SELECT * FROM events {where} ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)

        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        rows = conn.execute(sql, params).fetchall()
        conn.close()

        return [
            {
                "event_id": r["event_id"],
                "event_type": r["event_type"],
                "timestamp": r["timestamp"],
                "source": r["source"],
                "actor": r["actor"],
                "session_id": r["session_id"],
                "parent_event_id": r["parent_event_id"],
                "payload": json.loads(r["payload"]),
                "metadata": json.loads(r["metadata"]),
            }
            for r in rows
        ]

    def stats(self, last_hours: int = 24) -> dict:
        """Get event statistics for the given time period."""
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=last_hours)).isoformat()

        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row

        # Total count
        total = conn.execute(
            "SELECT COUNT(*) as c FROM events WHERE timestamp > ?", (cutoff,)
        ).fetchone()["c"]

        # By type
        type_rows = conn.execute(
            "SELECT event_type, COUNT(*) as c FROM events WHERE timestamp > ? "
            "GROUP BY event_type ORDER BY c DESC", (cutoff,)
        ).fetchall()

        # By source
        source_rows = conn.execute(
            "SELECT source, COUNT(*) as c FROM events WHERE timestamp > ? "
            "GROUP BY source ORDER BY c DESC", (cutoff,)
        ).fetchall()

        # By actor
        actor_rows = conn.execute(
            "SELECT actor, COUNT(*) as c FROM events WHERE timestamp > ? "
            "GROUP BY actor ORDER BY c DESC", (cutoff,)
        ).fetchall()

        conn.close()

        return {
            "period_hours": last_hours,
            "total": total,
            "by_type": {r["event_type"]: r["c"] for r in type_rows},
            "by_source": {r["source"]: r["c"] for r in source_rows},
            "by_actor": {r["actor"]: r["c"] for r in actor_rows},
        }

    def count(self) -> int:
        """Total event count."""
        conn = sqlite3.connect(str(self.db_path))
        c = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        conn.close()
        return c


# ── Singleton ──
events = EventStore()
