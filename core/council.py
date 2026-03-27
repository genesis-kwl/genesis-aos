#!/usr/bin/env python3
"""
Genesis Council — SQLite Message Queue for Inter-Role Communication.

Replaces file-based IPC (consultant_to_chat.md polling) with a proper
SQLite message queue. All Genesis roles communicate through this single
channel instead of writing/polling files.

Roles:
    chat      — Conversation surface, dispatches builds, stays present
    consultant — Reviews, analyzes, gives feedback (CoreAOS)
    builder   — Executes builds, modifies files (CLI worker)
    agent     — The heartbeat loop, monitors and routes

Usage:
    from core.council import council

    # Post a message
    council.post("consultant", "Architecture review: approved", thread_id="arch_review_001")

    # Get new messages since last check
    messages = council.get_messages(thread_id="arch_review_001", since="2026-03-26T00:00:00")

    # Get all pending messages for a role
    pending = council.pending_for("chat")

    # Mark messages as read
    council.mark_read(message_ids=[1, 2, 3])

    # Get thread summary
    summary = council.thread_summary("arch_review_001")

Storage: ~/AI/state/council.db
"""

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

# ── Config ──
DB_PATH = Path.home() / "AI" / "state" / "council.db"

_lock = threading.Lock()

# ── Role Definitions ──
ROLES = {
    "chat": {
        "description": "Conversation surface — dispatches builds, stays present with Founder",
        "can_post_to": ["consultant", "builder", "agent"],
        "function": "executor",
    },
    "consultant": {
        "description": "Reviews, analyzes, gives feedback — CoreAOS Genesis",
        "can_post_to": ["chat", "builder", "agent"],
        "function": "reviewer",
    },
    "builder": {
        "description": "Executes builds, modifies files — CLI worker instances",
        "can_post_to": ["chat", "consultant", "agent"],
        "function": "builder",
    },
    "agent": {
        "description": "The heartbeat loop — monitors, routes, bridges",
        "can_post_to": ["chat", "consultant", "builder"],
        "function": "router",
    },
}

# Message status lifecycle
STATUS_PENDING = "pending"
STATUS_READ = "read"
STATUS_ACTED = "acted"
STATUS_EXPIRED = "expired"

# Message priority
PRIORITY_NORMAL = 0
PRIORITY_HIGH = 1
PRIORITY_URGENT = 2


def _get_db():
    """Get a database connection with WAL mode for concurrent reads."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def _init_db(conn):
    """Create tables if they don't exist."""
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            role TEXT NOT NULL,
            target_role TEXT DEFAULT NULL,
            content TEXT NOT NULL,
            thread_id TEXT DEFAULT NULL,
            timestamp TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            priority INTEGER NOT NULL DEFAULT 0,
            meta TEXT DEFAULT '{}'
        );

        CREATE INDEX IF NOT EXISTS idx_messages_thread
            ON messages(thread_id);
        CREATE INDEX IF NOT EXISTS idx_messages_status
            ON messages(status);
        CREATE INDEX IF NOT EXISTS idx_messages_role
            ON messages(role);
        CREATE INDEX IF NOT EXISTS idx_messages_target
            ON messages(target_role, status);
        CREATE INDEX IF NOT EXISTS idx_messages_timestamp
            ON messages(timestamp);

        CREATE TABLE IF NOT EXISTS threads (
            thread_id TEXT PRIMARY KEY,
            topic TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            last_activity TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'active',
            participants TEXT DEFAULT '[]'
        );

        CREATE INDEX IF NOT EXISTS idx_threads_status
            ON threads(status);
    """)


class Council:
    """SQLite-backed message queue for Genesis inter-role communication."""

    def __init__(self):
        self._initialized = False

    def _ensure_init(self):
        if not self._initialized:
            with _lock:
                if not self._initialized:
                    conn = _get_db()
                    _init_db(conn)
                    conn.close()
                    self._initialized = True

    def post(self, role: str, content: str, thread_id: str = None,
             target_role: str = None, priority: int = PRIORITY_NORMAL,
             meta: dict = None) -> int:
        """Post a message to the council queue.

        Args:
            role: Who is posting (chat, consultant, builder, agent)
            content: Message content
            thread_id: Optional thread to group related messages
            target_role: Optional specific recipient role
            priority: 0=normal, 1=high, 2=urgent
            meta: Optional metadata dict

        Returns:
            Message ID
        """
        self._ensure_init()

        if role not in ROLES:
            raise ValueError(f"Unknown role: {role}. Valid: {list(ROLES.keys())}")
        if target_role and target_role not in ROLES:
            raise ValueError(f"Unknown target role: {target_role}. Valid: {list(ROLES.keys())}")

        now = datetime.now(timezone.utc).isoformat()
        meta_json = json.dumps(meta or {})

        with _lock:
            conn = _get_db()
            try:
                cursor = conn.execute(
                    """INSERT INTO messages (role, target_role, content, thread_id,
                       timestamp, status, priority, meta)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (role, target_role, content, thread_id, now,
                     STATUS_PENDING, priority, meta_json),
                )
                msg_id = cursor.lastrowid

                # Update or create thread
                if thread_id:
                    existing = conn.execute(
                        "SELECT thread_id, participants FROM threads WHERE thread_id = ?",
                        (thread_id,),
                    ).fetchone()

                    if existing:
                        participants = json.loads(existing["participants"])
                        if role not in participants:
                            participants.append(role)
                        conn.execute(
                            """UPDATE threads SET last_activity = ?, participants = ?
                               WHERE thread_id = ?""",
                            (now, json.dumps(participants), thread_id),
                        )
                    else:
                        conn.execute(
                            """INSERT INTO threads (thread_id, created_at, last_activity,
                               participants)
                               VALUES (?, ?, ?, ?)""",
                            (thread_id, now, now, json.dumps([role])),
                        )

                conn.commit()
                return msg_id
            finally:
                conn.close()

    def get_messages(self, thread_id: str = None, since: str = None,
                     role: str = None, status: str = None,
                     limit: int = 50) -> list:
        """Get messages with optional filters.

        Args:
            thread_id: Filter by thread
            since: ISO timestamp — only messages after this time
            role: Filter by sender role
            status: Filter by status (pending, read, acted, expired)
            limit: Max messages to return

        Returns:
            List of message dicts
        """
        self._ensure_init()

        conditions = []
        params = []

        if thread_id:
            conditions.append("thread_id = ?")
            params.append(thread_id)
        if since:
            conditions.append("timestamp > ?")
            params.append(since)
        if role:
            conditions.append("role = ?")
            params.append(role)
        if status:
            conditions.append("status = ?")
            params.append(status)

        where = " AND ".join(conditions) if conditions else "1=1"

        with _lock:
            conn = _get_db()
            try:
                rows = conn.execute(
                    f"""SELECT id, role, target_role, content, thread_id,
                        timestamp, status, priority, meta
                        FROM messages WHERE {where}
                        ORDER BY timestamp ASC LIMIT ?""",
                    params + [limit],
                ).fetchall()
                return [dict(row) for row in rows]
            finally:
                conn.close()

    def pending_for(self, target_role: str, limit: int = 50) -> list:
        """Get all pending messages targeted at a specific role.

        Args:
            target_role: The role to get pending messages for
            limit: Max messages

        Returns:
            List of pending message dicts
        """
        self._ensure_init()

        with _lock:
            conn = _get_db()
            try:
                rows = conn.execute(
                    """SELECT id, role, target_role, content, thread_id,
                       timestamp, status, priority, meta
                       FROM messages
                       WHERE (target_role = ? OR target_role IS NULL)
                       AND status = ?
                       ORDER BY priority DESC, timestamp ASC
                       LIMIT ?""",
                    (target_role, STATUS_PENDING, limit),
                ).fetchall()
                return [dict(row) for row in rows]
            finally:
                conn.close()

    def mark_read(self, message_ids: list) -> int:
        """Mark messages as read.

        Args:
            message_ids: List of message IDs to mark

        Returns:
            Number of messages updated
        """
        self._ensure_init()
        if not message_ids:
            return 0

        placeholders = ",".join("?" for _ in message_ids)

        with _lock:
            conn = _get_db()
            try:
                cursor = conn.execute(
                    f"UPDATE messages SET status = ? WHERE id IN ({placeholders})",
                    [STATUS_READ] + list(message_ids),
                )
                conn.commit()
                return cursor.rowcount
            finally:
                conn.close()

    def mark_acted(self, message_ids: list) -> int:
        """Mark messages as acted upon.

        Args:
            message_ids: List of message IDs

        Returns:
            Number of messages updated
        """
        self._ensure_init()
        if not message_ids:
            return 0

        placeholders = ",".join("?" for _ in message_ids)

        with _lock:
            conn = _get_db()
            try:
                cursor = conn.execute(
                    f"UPDATE messages SET status = ? WHERE id IN ({placeholders})",
                    [STATUS_ACTED] + list(message_ids),
                )
                conn.commit()
                return cursor.rowcount
            finally:
                conn.close()

    def thread_summary(self, thread_id: str) -> dict:
        """Get summary of a thread.

        Args:
            thread_id: Thread to summarize

        Returns:
            Dict with thread metadata and message count
        """
        self._ensure_init()

        with _lock:
            conn = _get_db()
            try:
                thread = conn.execute(
                    "SELECT * FROM threads WHERE thread_id = ?",
                    (thread_id,),
                ).fetchone()

                if not thread:
                    return {"thread_id": thread_id, "exists": False}

                counts = conn.execute(
                    """SELECT status, COUNT(*) as count FROM messages
                       WHERE thread_id = ? GROUP BY status""",
                    (thread_id,),
                ).fetchall()

                return {
                    "thread_id": thread_id,
                    "exists": True,
                    "topic": thread["topic"],
                    "created_at": thread["created_at"],
                    "last_activity": thread["last_activity"],
                    "status": thread["status"],
                    "participants": json.loads(thread["participants"]),
                    "message_counts": {row["status"]: row["count"] for row in counts},
                }
            finally:
                conn.close()

    def active_threads(self, limit: int = 20) -> list:
        """Get active threads sorted by last activity.

        Returns:
            List of thread summary dicts
        """
        self._ensure_init()

        with _lock:
            conn = _get_db()
            try:
                rows = conn.execute(
                    """SELECT thread_id, topic, created_at, last_activity,
                       status, participants
                       FROM threads WHERE status = 'active'
                       ORDER BY last_activity DESC LIMIT ?""",
                    (limit,),
                ).fetchall()
                return [
                    {
                        "thread_id": row["thread_id"],
                        "topic": row["topic"],
                        "created_at": row["created_at"],
                        "last_activity": row["last_activity"],
                        "participants": json.loads(row["participants"]),
                    }
                    for row in rows
                ]
            finally:
                conn.close()

    def expire_old(self, hours: int = 24) -> int:
        """Expire pending messages older than N hours.

        Args:
            hours: Age threshold for expiration

        Returns:
            Number of messages expired
        """
        self._ensure_init()

        cutoff = datetime.now(timezone.utc).isoformat()
        # Calculate cutoff by subtracting hours
        from datetime import timedelta
        cutoff_dt = datetime.now(timezone.utc) - timedelta(hours=hours)
        cutoff = cutoff_dt.isoformat()

        with _lock:
            conn = _get_db()
            try:
                cursor = conn.execute(
                    """UPDATE messages SET status = ?
                       WHERE status = ? AND timestamp < ?""",
                    (STATUS_EXPIRED, STATUS_PENDING, cutoff),
                )
                conn.commit()
                return cursor.rowcount
            finally:
                conn.close()

    def stats(self) -> dict:
        """Get council queue statistics.

        Returns:
            Dict with message counts by status and role
        """
        self._ensure_init()

        with _lock:
            conn = _get_db()
            try:
                by_status = conn.execute(
                    "SELECT status, COUNT(*) as count FROM messages GROUP BY status"
                ).fetchall()

                by_role = conn.execute(
                    "SELECT role, COUNT(*) as count FROM messages GROUP BY role"
                ).fetchall()

                thread_count = conn.execute(
                    "SELECT COUNT(*) as count FROM threads WHERE status = 'active'"
                ).fetchone()

                return {
                    "by_status": {row["status"]: row["count"] for row in by_status},
                    "by_role": {row["role"]: row["count"] for row in by_role},
                    "active_threads": thread_count["count"] if thread_count else 0,
                }
            finally:
                conn.close()


# ── Module-level singleton ──
council = Council()


# ── Convenience functions (match task description interface) ──

def post_message(role: str, content: str, thread_id: str = None, **kwargs) -> int:
    """Post a message to the council. Convenience wrapper."""
    return council.post(role, content, thread_id=thread_id, **kwargs)


def get_messages(thread_id: str = None, since: str = None, **kwargs) -> list:
    """Get messages. Convenience wrapper."""
    return council.get_messages(thread_id=thread_id, since=since, **kwargs)
