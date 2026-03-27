#!/usr/bin/env python3
"""
Conversation Store — Cross-surface conversation memory for Genesis AOS.
SQLite + FTS5. Local. No dependencies. No external services.

Every surface (Telegram, CLI, App) writes here. Brain reads to build
context for any instance. This is what makes Genesis one person across
all channels.

Usage:
    from core.conversation_store import convo

    # Write (Brain writes after every interaction)
    convo.append("telegram", "sess-123", "founder", "what am I working on?")
    convo.append("telegram", "sess-123", "genesis", "The revenue dashboard.")

    # Read recent across ALL surfaces (for prompt injection)
    context = convo.recent(10)

    # Search
    results = convo.search("revenue dashboard")

    # Context block for prompt injection
    block = convo.context_for("revenue")

Storage: ~/AI/state/conversations.db
"""

import hashlib
import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

DB_PATH = Path.home() / "AI" / "state" / "conversations.db"

_lock = threading.Lock()


def _get_db():
    """Get a database connection."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def _init_db(conn):
    """Create tables if they don't exist."""
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            surface TEXT NOT NULL,
            session_id TEXT DEFAULT '',
            unified_session TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            content_hash TEXT NOT NULL,
            meta TEXT DEFAULT '{}',
            created_at TEXT NOT NULL
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS conversations_fts USING fts5(
            content, surface, role,
            content='conversations',
            content_rowid='id'
        );

        CREATE TRIGGER IF NOT EXISTS conv_ai AFTER INSERT ON conversations BEGIN
            INSERT INTO conversations_fts(rowid, content, surface, role)
            VALUES (new.id, new.content, new.surface, new.role);
        END;

        CREATE TRIGGER IF NOT EXISTS conv_ad AFTER DELETE ON conversations BEGIN
            INSERT INTO conversations_fts(conversations_fts, rowid, content, surface, role)
            VALUES ('delete', old.id, old.content, old.surface, old.role);
        END;

        CREATE TRIGGER IF NOT EXISTS conv_au AFTER UPDATE ON conversations BEGIN
            INSERT INTO conversations_fts(conversations_fts, rowid, content, surface, role)
            VALUES ('delete', old.id, old.content, old.surface, old.role);
            INSERT INTO conversations_fts(rowid, content, surface, role)
            VALUES (new.id, new.content, new.surface, new.role);
        END;

        CREATE INDEX IF NOT EXISTS idx_conv_surface ON conversations(surface);
        CREATE INDEX IF NOT EXISTS idx_conv_unified ON conversations(unified_session);
        CREATE INDEX IF NOT EXISTS idx_conv_created ON conversations(created_at);
        CREATE INDEX IF NOT EXISTS idx_conv_hash ON conversations(content_hash);
    """)
    conn.commit()


def _content_hash(content):
    """SHA256 hash for dedup."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]


class ConversationStore:

    def __init__(self):
        conn = _get_db()
        _init_db(conn)
        conn.close()

    def current_unified_session(self):
        """Get or create today's unified session ID.
        Format: us-YYYYMMDD-NNN (increments if multiple sessions per day)."""
        today = datetime.now().strftime("%Y%m%d")
        prefix = f"us-{today}-"

        conn = _get_db()
        try:
            row = conn.execute(
                "SELECT unified_session FROM conversations "
                "WHERE unified_session LIKE ? "
                "ORDER BY created_at DESC LIMIT 1",
                (prefix + "%",)
            ).fetchone()
            if row:
                return row["unified_session"]
            return prefix + "001"
        finally:
            conn.close()

    def append(self, surface, session_id, role, content, meta=None):
        """Write a message. Returns row ID, or None if duplicate."""
        if not content or not content.strip():
            return None

        ch = _content_hash(f"{surface}:{role}:{content}")
        meta_str = json.dumps(meta) if meta else "{}"
        ts = datetime.now().isoformat()
        unified = self.current_unified_session()

        with _lock:
            conn = _get_db()
            try:
                # Dedup: same content from same surface+role in last 60s
                existing = conn.execute(
                    "SELECT id FROM conversations "
                    "WHERE content_hash = ? AND surface = ? AND role = ? "
                    "AND created_at > datetime('now', '-60 seconds')",
                    (ch, surface, role)
                ).fetchone()
                if existing:
                    return None

                cur = conn.execute(
                    "INSERT INTO conversations "
                    "(surface, session_id, unified_session, role, content, content_hash, meta, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (surface, session_id or "", unified, role, content.strip(), ch, meta_str, ts)
                )
                conn.commit()
                return cur.lastrowid
            finally:
                conn.close()

    def recent(self, n=20, surface=None, role=None):
        """Last N messages across ALL surfaces. Formatted for prompt injection."""
        conn = _get_db()
        try:
            conditions = []
            params = []
            if surface:
                conditions.append("surface = ?")
                params.append(surface)
            if role:
                conditions.append("role = ?")
                params.append(role)
            where = "WHERE " + " AND ".join(conditions) if conditions else ""
            rows = conn.execute(
                f"SELECT * FROM conversations {where} "
                "ORDER BY created_at DESC LIMIT ?",
                params + [n]
            ).fetchall()
            return [dict(r) for r in reversed(rows)]
        finally:
            conn.close()

    def recent_formatted(self, n=20):
        """Recent messages formatted for prompt injection."""
        rows = self.recent(n)
        if not rows:
            return ""
        lines = []
        for r in rows:
            ts = r["created_at"][11:16]  # HH:MM
            lines.append(f"[{ts} {r['surface']}/{r['role']}] {r['content'][:300]}")
        return "\n".join(lines)

    def session(self, unified_session):
        """Full cross-surface thread for a unified session."""
        conn = _get_db()
        try:
            rows = conn.execute(
                "SELECT * FROM conversations WHERE unified_session = ? "
                "ORDER BY created_at ASC",
                (unified_session,)
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def search(self, query, n=10, surface=None):
        """Full-text search with FTS5. Ranked by relevance."""
        conn = _get_db()
        try:
            if surface:
                rows = conn.execute(
                    "SELECT c.*, rank FROM conversations_fts f "
                    "JOIN conversations c ON c.id = f.rowid "
                    "WHERE conversations_fts MATCH ? AND c.surface = ? "
                    "ORDER BY rank LIMIT ?",
                    (query, surface, n)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT c.*, rank FROM conversations_fts f "
                    "JOIN conversations c ON c.id = f.rowid "
                    "WHERE conversations_fts MATCH ? "
                    "ORDER BY rank LIMIT ?",
                    (query, n)
                ).fetchall()
            return [dict(r) for r in rows]
        except Exception:
            return self._search_fallback(query, n, surface)
        finally:
            conn.close()

    def _search_fallback(self, query, n, surface):
        """Fallback search using LIKE when FTS5 query fails."""
        conn = _get_db()
        try:
            words = query.split()
            conditions = " AND ".join(["content LIKE ?"] * len(words))
            params = [f"%{w}%" for w in words]
            if surface:
                conditions += " AND surface = ?"
                params.append(surface)
            rows = conn.execute(
                f"SELECT * FROM conversations WHERE {conditions} "
                "ORDER BY created_at DESC LIMIT ?",
                params + [n]
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def context_for(self, topic, max_chars=3000):
        """Build a context block for prompt injection."""
        results = self.search(topic, n=12)
        if not results:
            return ""

        lines = [f"## Conversation Context: {topic}"]
        total = 0
        for r in results:
            ts = r["created_at"][:16].replace("T", " ")
            surface = r["surface"]
            role = r["role"]
            content = r["content"][:250]
            chunk = f"- [{ts} {surface}/{role}] {content}"
            if total + len(chunk) > max_chars:
                break
            lines.append(chunk)
            total += len(chunk)
        return "\n".join(lines)

    def stats(self):
        """Conversation statistics."""
        conn = _get_db()
        try:
            total = conn.execute("SELECT COUNT(*) as c FROM conversations").fetchone()["c"]
            by_surface = conn.execute(
                "SELECT surface, COUNT(*) as c FROM conversations GROUP BY surface ORDER BY c DESC"
            ).fetchall()
            by_role = conn.execute(
                "SELECT role, COUNT(*) as c FROM conversations GROUP BY role ORDER BY c DESC"
            ).fetchall()
            sessions = conn.execute(
                "SELECT COUNT(DISTINCT unified_session) as c FROM conversations"
            ).fetchone()["c"]
            return {
                "total": total,
                "sessions": sessions,
                "by_surface": {r["surface"]: r["c"] for r in by_surface},
                "by_role": {r["role"]: r["c"] for r in by_role},
            }
        finally:
            conn.close()

    def status(self):
        """Human-readable status."""
        s = self.stats()
        lines = [f"Conversation Store — {s['total']} messages, {s['sessions']} sessions"]
        if s["by_surface"]:
            lines.append(f"Surfaces: {', '.join(f'{k}({v})' for k,v in s['by_surface'].items())}")
        if s["by_role"]:
            lines.append(f"Roles: {', '.join(f'{k}({v})' for k,v in s['by_role'].items())}")
        return "\n".join(lines)


# Singleton
convo = ConversationStore()


if __name__ == "__main__":
    import sys
    args = sys.argv[1:]
    cmd = args[0] if args else "status"

    if cmd == "status":
        print(convo.status())
    elif cmd == "recent":
        n = int(args[1]) if len(args) > 1 else 10
        print(convo.recent_formatted(n) or "(no messages)")
    elif cmd == "search" and len(args) > 1:
        q = " ".join(args[1:])
        results = convo.search(q)
        for r in results:
            ts = r["created_at"][:16].replace("T", " ")
            print(f"[{ts} {r['surface']}/{r['role']}] {r['content'][:100]}")
    elif cmd == "context" and len(args) > 1:
        print(convo.context_for(" ".join(args[1:])))
    elif cmd == "test":
        # Quick self-test
        rid1 = convo.append("test-cli", "s1", "founder", "working on the revenue dashboard")
        rid2 = convo.append("test-telegram", "s2", "founder", "what am I working on?")
        rid3 = convo.append("test-telegram", "s2", "genesis", "The revenue dashboard.")
        print(f"Wrote 3 messages: {rid1}, {rid2}, {rid3}")
        print(f"\nRecent:\n{convo.recent_formatted(5)}")
        print(f"\nSearch 'revenue':")
        for r in convo.search("revenue"):
            print(f"  [{r['surface']}/{r['role']}] {r['content'][:80]}")
        print(f"\n{convo.status()}")
    else:
        print("Usage: conversation_store.py [status|recent [n]|search <q>|context <topic>|test]")
