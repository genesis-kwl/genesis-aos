#!/usr/bin/env python3
"""
Genesis Memory — Long-term searchable memory for Genesis AOS.
SQLite + FTS5. Local. No dependencies. No external services.

Replaces: JSON index scanning in memory_store.py
Addresses: Risk #2 (stream as single awareness layer)
           Risk #5 (no rollback — SQLite gives transactional state)

Usage:
    from core.genesis_memory import mem

    # Store
    mem.save("decision", "Three-pillar architecture locked", source="founder",
             tags=["architecture", "pillar"])

    # Search (full-text, ranked by relevance + recency)
    results = mem.search("pillar architecture")

    # Recent
    results = mem.recent(10, category="decision")

    # Context block (for injecting into model prompts)
    context = mem.context_for("model architecture")

    # Ingest from nerve stream (call periodically)
    mem.ingest_stream()

Storage: ~/AI/memory/genesis_memory.db
"""

import json
import math
import re
import sqlite3
import threading
from datetime import datetime, timedelta
from pathlib import Path

from core.memory_reconciler import reconciler

DB_PATH = Path.home() / "AI" / "memory" / "genesis_memory.db"
STREAM_PATH = Path.home() / "AI" / "state" / "genesis_stream.jsonl"
CORE_BROADCAST_PATH = Path.home() / "AI" / "state" / "core_memory_broadcast.md"

_lock = threading.Lock()

CATEGORIES = {
    "decision", "conversation", "build", "insight",
    "fact", "task", "event", "audit", "strategy",
    "research", "directive", "pattern",
}

VALID_TIERS = {"core", "active", "archive"}

# Map legacy categories to reconciler types
CATEGORY_TO_TYPE = {
    "decision": "fact",
    "conversation": "reflection",
    "insight": "reflection",
    "build": "event",
    "task": "event",
    "event": "event",
    "audit": "event",
    "correction": "fact",
    "research": "reflection",
    "personal": "fact",
    "pattern": "reflection",
    "relationship": "relationship",
    "strategy": "reflection",
    "goal": "fact",
    "infrastructure": "fact",
    "product": "fact",
    "project": "fact",
    "directive": "fact",
    "fact": "fact",
}

# Map legacy source values to reconciler source_surface
SOURCE_TO_SURFACE = {
    "brain": "cli",
    "genesis": "cli",
    "founder": "manual",
    "telegram": "telegram",
}


def _get_db():
    """Get a thread-local database connection."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def _init_db(conn):
    """Create tables if they don't exist."""
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL,
            content TEXT NOT NULL,
            source TEXT DEFAULT 'genesis',
            tags TEXT DEFAULT '',
            meta TEXT DEFAULT '{}',
            created_at TEXT NOT NULL,
            stream_t TEXT DEFAULT ''
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
            content, category, source, tags,
            content='memories',
            content_rowid='id'
        );

        CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories BEGIN
            INSERT INTO memories_fts(rowid, content, category, source, tags)
            VALUES (new.id, new.content, new.category, new.source, new.tags);
        END;

        CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories BEGIN
            INSERT INTO memories_fts(memories_fts, rowid, content, category, source, tags)
            VALUES ('delete', old.id, old.content, old.category, old.source, old.tags);
        END;

        CREATE TRIGGER IF NOT EXISTS memories_au AFTER UPDATE ON memories BEGIN
            INSERT INTO memories_fts(memories_fts, rowid, content, category, source, tags)
            VALUES ('delete', old.id, old.content, old.category, old.source, old.tags);
            INSERT INTO memories_fts(rowid, content, category, source, tags)
            VALUES (new.id, new.content, new.category, new.source, new.tags);
        END;

        CREATE INDEX IF NOT EXISTS idx_memories_category ON memories(category);
        CREATE INDEX IF NOT EXISTS idx_memories_created ON memories(created_at);
        CREATE INDEX IF NOT EXISTS idx_memories_source ON memories(source);
        CREATE INDEX IF NOT EXISTS idx_memories_stream_t ON memories(stream_t);

        CREATE TABLE IF NOT EXISTS memory_meta (
            memory_id INTEGER PRIMARY KEY,
            promoted BOOLEAN DEFAULT 0,
            archived BOOLEAN DEFAULT 0,
            recall_count INTEGER DEFAULT 0,
            last_recalled_at TEXT,
            consolidated_into INTEGER,
            FOREIGN KEY (memory_id) REFERENCES memories(id)
        );

        CREATE INDEX IF NOT EXISTS idx_meta_promoted ON memory_meta(promoted);
        CREATE INDEX IF NOT EXISTS idx_meta_archived ON memory_meta(archived);
    """)
    conn.commit()

    # Add tier column if it doesn't exist
    existing_cols = {row[1] for row in conn.execute("PRAGMA table_info(memories)").fetchall()}
    if "tier" not in existing_cols:
        conn.execute("ALTER TABLE memories ADD COLUMN tier TEXT DEFAULT 'active'")
        conn.commit()

    # Create index on tier for fast lookups
    conn.execute("CREATE INDEX IF NOT EXISTS idx_memories_tier ON memories(tier)")
    conn.commit()


class GenesisMemory:

    def __init__(self):
        conn = _get_db()
        _init_db(conn)
        conn.close()

    def save(self, category, content, source="genesis", tags=None, meta=None, stream_t=""):
        """Store a memory via the reconciler. Returns the row ID."""
        cat = category if category in CATEGORIES else "fact"
        mem_type = CATEGORY_TO_TYPE.get(cat, "fact")
        source_surface = SOURCE_TO_SURFACE.get(source, "cli")

        mid, conflicts = reconciler.write(
            content=content,
            type=mem_type,
            subject="",
            tags=tags,
            source_surface=source_surface,
            meta=meta,
            confidence=1.0,
            decay_eligible=True,
        )

        # Update the row with legacy fields the reconciler doesn't set:
        # category, source (original string), stream_t
        with _lock:
            conn = _get_db()
            try:
                conn.execute(
                    "UPDATE memories SET category = ?, source = ?, stream_t = ? WHERE id = ?",
                    (cat, source, stream_t, mid)
                )
                conn.commit()
            finally:
                conn.close()

        return mid

    def search(self, query, n=10, category=None):
        """Full-text search with FTS5. Ranked by relevance. Excludes archived entries."""
        conn = _get_db()
        try:
            if category:
                rows = conn.execute(
                    "SELECT m.*, rank FROM memories_fts f "
                    "JOIN memories m ON m.id = f.rowid "
                    "LEFT JOIN memory_meta mm ON mm.memory_id = m.id "
                    "WHERE memories_fts MATCH ? AND m.category = ? "
                    "AND (mm.archived IS NULL OR mm.archived = 0) "
                    "ORDER BY rank LIMIT ?",
                    (query, category, n)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT m.*, rank FROM memories_fts f "
                    "JOIN memories m ON m.id = f.rowid "
                    "LEFT JOIN memory_meta mm ON mm.memory_id = m.id "
                    "WHERE memories_fts MATCH ? "
                    "AND (mm.archived IS NULL OR mm.archived = 0) "
                    "ORDER BY rank LIMIT ?",
                    (query, n)
                ).fetchall()
            results = [dict(r) for r in rows]
            self._track_recalls([r["id"] for r in results])
            return results
        except Exception:
            # FTS query syntax error — fall back to LIKE
            return self._search_fallback(query, n, category)
        finally:
            conn.close()

    def _search_fallback(self, query, n, category):
        """Fallback search using LIKE when FTS5 query fails."""
        conn = _get_db()
        try:
            words = query.split()
            conditions = " AND ".join(["content LIKE ?"] * len(words))
            params = [f"%{w}%" for w in words]
            if category:
                conditions += " AND category = ?"
                params.append(category)
            rows = conn.execute(
                f"SELECT * FROM memories WHERE {conditions} "
                "ORDER BY created_at DESC LIMIT ?",
                params + [n]
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def _track_recalls(self, memory_ids):
        """Update recall_count and last_recalled_at in memory_meta for each recalled memory."""
        if not memory_ids:
            return
        now = datetime.now().isoformat()
        with _lock:
            conn = _get_db()
            try:
                for mid in memory_ids:
                    # Ensure memory_meta row exists
                    conn.execute(
                        "INSERT OR IGNORE INTO memory_meta (memory_id) VALUES (?)",
                        (mid,)
                    )
                    conn.execute(
                        "UPDATE memory_meta SET recall_count = recall_count + 1, "
                        "last_recalled_at = ? WHERE memory_id = ?",
                        (now, mid)
                    )
                conn.commit()
            finally:
                conn.close()

    def promote_to_core(self, memory_id):
        """Promote a single memory to tier='core' and mark it non-decayable.
        Automatically triggers broadcast so all instances see the change."""
        with _lock:
            conn = _get_db()
            try:
                conn.execute(
                    "UPDATE memories SET tier = 'core', decay_eligible = 0 WHERE id = ?",
                    (memory_id,)
                )
                # Ensure memory_meta row exists and mark promoted
                conn.execute(
                    "INSERT OR IGNORE INTO memory_meta (memory_id) VALUES (?)",
                    (memory_id,)
                )
                conn.execute(
                    "UPDATE memory_meta SET promoted = 1 WHERE memory_id = ?",
                    (memory_id,)
                )
                conn.commit()
            finally:
                conn.close()
        self.broadcast_core_memories()

    def save_core(self, category, content, source="genesis", tags=None, meta=None):
        """Save a memory and immediately promote it to core tier.
        Use this for decisions/directives that ALL Genesis instances must know."""
        mid = self.save(category, content, source=source, tags=tags, meta=meta)
        self.promote_to_core(mid)
        return mid

    def broadcast_core_memories(self):
        """Write all core memories to a shared broadcast file that any Genesis
        instance can read on session start — no DB access needed.

        File: ~/AI/state/core_memory_broadcast.md

        This is the cross-instance broadcast mechanism. When any instance saves
        or promotes a core memory, this file is regenerated so all other instances
        (all Genesis instances) see the update on their next session start."""
        cores = self.core_memories(max_results=100)
        now = datetime.now().isoformat()

        lines = [
            "# Genesis Core Memory Broadcast",
            f"**Last updated:** {now}",
            f"**Total core memories:** {len(cores)}",
            "",
            "This file is auto-generated by `genesis_memory.py`. Every Genesis instance",
            "reads this on session start. Do not edit manually — changes are overwritten.",
            "",
            "---",
            "",
        ]

        # Group by category
        by_cat = {}
        for m in cores:
            cat = m.get("category", "unknown")
            by_cat.setdefault(cat, []).append(m)

        for cat in sorted(by_cat.keys()):
            lines.append(f"## {cat.upper()}")
            lines.append("")
            for m in by_cat[cat]:
                mid = m.get("id", "?")
                ts = m.get("created_at", "")[:16].replace("T", " ")
                src = m.get("source", "")
                content = m.get("content", "").replace("\n", " ").strip()
                tags_str = m.get("tags", "")
                line = f"- **[{mid}]** ({ts}, {src}) {content}"
                if tags_str:
                    line += f" `[{tags_str}]`"
                lines.append(line)
            lines.append("")

        CORE_BROADCAST_PATH.parent.mkdir(parents=True, exist_ok=True)
        CORE_BROADCAST_PATH.write_text("\n".join(lines))
        return str(CORE_BROADCAST_PATH)

    def check_promotions(self):
        """Auto-promote memories to core tier based on recall frequency, category, or tags.
        Returns list of promoted memory IDs."""
        promoted_ids = []
        conn = _get_db()
        try:
            # 1. High recall count (>=3) → core
            rows = conn.execute(
                "SELECT mm.memory_id FROM memory_meta mm "
                "JOIN memories m ON m.id = mm.memory_id "
                "WHERE mm.recall_count >= 3 AND (m.tier IS NULL OR m.tier != 'core')"
            ).fetchall()
            promoted_ids.extend(r["memory_id"] for r in rows)

            # 2. Category = directive or pattern → core
            rows = conn.execute(
                "SELECT id FROM memories "
                "WHERE category IN ('directive', 'pattern') "
                "AND (tier IS NULL OR tier != 'core')"
            ).fetchall()
            promoted_ids.extend(r["id"] for r in rows)

            # 3. Tags contain 'core-candidate' → core
            rows = conn.execute(
                "SELECT id FROM memories "
                "WHERE tags LIKE '%core-candidate%' "
                "AND (tier IS NULL OR tier != 'core')"
            ).fetchall()
            promoted_ids.extend(r["id"] for r in rows)
        finally:
            conn.close()

        # Deduplicate and promote
        promoted_ids = list(set(promoted_ids))
        for mid in promoted_ids:
            self.promote_to_core(mid)

        return promoted_ids

    def core_memories(self, max_results=50):
        """Return all tier='core' memories. These should always be included in context."""
        conn = _get_db()
        try:
            rows = conn.execute(
                "SELECT * FROM memories WHERE tier = 'core' "
                "ORDER BY created_at DESC LIMIT ?",
                (max_results,)
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def recent(self, n=10, category=None, source=None):
        """Most recent memories, optionally filtered."""
        conn = _get_db()
        try:
            conditions = []
            params = []
            if category:
                conditions.append("category = ?")
                params.append(category)
            if source:
                conditions.append("source = ?")
                params.append(source)
            where = "WHERE " + " AND ".join(conditions) if conditions else ""
            rows = conn.execute(
                f"SELECT * FROM memories {where} ORDER BY created_at DESC LIMIT ?",
                params + [n]
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def context_for(self, topic, max_chars=2000):
        """Build a context block for prompt injection.
        Core memories are always included first, then topic-relevant results."""
        core = self.core_memories(max_results=20)
        results = self.search(topic, n=8)

        # Deduplicate: core IDs first, then search results that aren't already in core
        core_ids = {r["id"] for r in core}
        search_only = [r for r in results if r["id"] not in core_ids]

        lines = []
        total = 0

        # Core memories block
        if core:
            lines.append("## Core Memories (always loaded)")
            for r in core:
                ts = r["created_at"][:16].replace("T", " ")
                cat = r["category"].upper()
                src = r["source"]
                content = r["content"][:300]
                chunk = f"- [{ts}] {cat} ({src}): {content}"
                if total + len(chunk) > max_chars:
                    break
                lines.append(chunk)
                total += len(chunk)

        # Topic-relevant memories
        if search_only:
            lines.append(f"\n## Memory: {topic}")
            for r in search_only:
                ts = r["created_at"][:16].replace("T", " ")
                cat = r["category"].upper()
                src = r["source"]
                content = r["content"][:300]
                chunk = f"- [{ts}] {cat} ({src}): {content}"
                if total + len(chunk) > max_chars:
                    break
                lines.append(chunk)
                total += len(chunk)

        if not lines:
            return ""
        return "\n".join(lines)

    def ingest_stream(self, since=None):
        """Ingest significant events from the nerve stream into memory.
        Only ingests events not already stored (by stream timestamp)."""
        if not STREAM_PATH.exists():
            return 0

        # Get the latest stream_t we've already ingested
        conn = _get_db()
        try:
            row = conn.execute(
                "SELECT MAX(stream_t) as last_t FROM memories WHERE stream_t != ''"
            ).fetchone()
            last_t = row["last_t"] or "" if row else ""
        finally:
            conn.close()

        if since:
            last_t = since

        # Read new stream events
        lines = STREAM_PATH.read_text().strip().splitlines()
        ingested = 0

        # Significant actions worth remembering
        significant = {
            "decided", "completed", "session_end", "governance",
            "responded", "perspective", "dispatch", "conversation",
            "built", "deployed", "error", "timeout",
        }

        for line in lines:
            try:
                event = json.loads(line)
            except Exception:
                continue

            t = event.get("t", "")
            if t <= last_t:
                continue

            action = event.get("action", "")
            if action not in significant:
                continue

            source = event.get("source", "unknown")
            summary = event.get("summary", "")
            if not summary:
                continue

            # Map stream actions to memory categories
            cat_map = {
                "decided": "decision",
                "completed": "build",
                "session_end": "event",
                "governance": "audit",
                "responded": "conversation",
                "perspective": "conversation",
                "dispatch": "task",
                "conversation": "conversation",
                "built": "build",
                "deployed": "build",
                "error": "event",
                "timeout": "event",
            }
            category = cat_map.get(action, "event")
            meta = event.get("meta", {})

            self.save(
                category=category,
                content=summary,
                source=source,
                tags=[action],
                meta=meta,
                stream_t=t,
            )
            ingested += 1

        return ingested

    def stats(self):
        """Memory statistics."""
        conn = _get_db()
        try:
            total = conn.execute("SELECT COUNT(*) as c FROM memories").fetchone()["c"]
            by_cat = conn.execute(
                "SELECT category, COUNT(*) as c FROM memories GROUP BY category ORDER BY c DESC"
            ).fetchall()
            by_src = conn.execute(
                "SELECT source, COUNT(*) as c FROM memories GROUP BY source ORDER BY c DESC"
            ).fetchall()
            return {
                "total": total,
                "by_category": {r["category"]: r["c"] for r in by_cat},
                "by_source": {r["source"]: r["c"] for r in by_src},
            }
        finally:
            conn.close()

    def write_context_file(self, n=15):
        """Write recent memory summary to a flat file for the app to read."""
        results = self.recent(n)
        if not results:
            return
        lines = ["GENESIS LONG-TERM MEMORY (recent):"]
        for r in results:
            ts = r["created_at"][:16].replace("T", " ")
            cat = r["category"].upper()
            src = r["source"]
            content = r["content"][:150]
            lines.append(f"- [{ts}] {cat} ({src}): {content}")
        path = Path.home() / "AI" / "state" / "memory_context.txt"
        path.write_text("\n".join(lines))

    def save_decision(self, decision, reasoning, source="genesis",
                       founder_said="", affects=None, tags=None):
        """Save decision to both memory DB (searchable via reconciler) and decision journal (VX brief)."""
        source_surface = SOURCE_TO_SURFACE.get(source, "cli")
        meta = {"reasoning": reasoning, "founder_said": founder_said,
                "affects": affects or []}

        mid, conflicts = reconciler.write(
            content=decision,
            type="fact",
            subject="",
            tags=tags,
            source_surface=source_surface,
            meta=meta,
            confidence=1.0,
            decay_eligible=True,
        )

        # Update legacy fields
        with _lock:
            conn = _get_db()
            try:
                conn.execute(
                    "UPDATE memories SET category = ?, source = ? WHERE id = ?",
                    ("decision", source, mid)
                )
                conn.commit()
            finally:
                conn.close()

        _append_decision_journal(decision, reasoning, source, founder_said, affects, tags)

    def pending_conflicts(self):
        """Return all unresolved memory conflicts for surfacing."""
        return reconciler.pending_conflicts()

    def resolve_conflict(self, conflict_id, resolution, resolved_by='genesis', rationale=''):
        """Resolve a pending memory conflict."""
        return reconciler.resolve_conflict(conflict_id, resolution, resolved_by, rationale)

    def run_decay(self):
        """Run decay pass on eligible memories. Returns (decayed_count, reduced_count)."""
        return reconciler.decay_pass()

    def status(self):
        """Human-readable status."""
        s = self.stats()
        lines = [f"Genesis Memory — {s['total']} entries"]
        for cat, count in s["by_category"].items():
            lines.append(f"  {cat:15} {count}")
        if s["by_source"]:
            lines.append(f"\nSources: {', '.join(f'{k}({v})' for k,v in s['by_source'].items())}")
        return "\n".join(lines)


# -- Decision Journal --------------------------------------------------------
DECISION_JOURNAL = Path.home() / "AI" / "state" / "decision_journal.jsonl"


def _append_decision_journal(decision, reasoning, source, founder_said, affects, tags):
    """Append a decision to the shared decision journal (read by VX brief)."""
    try:
        entry = {
            "id": f"DJ-{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "t": datetime.now().isoformat(),
            "decision": decision,
            "reasoning": reasoning,
            "founder_said": founder_said or "",
            "source": source,
            "affects": affects or [],
            "tags": tags or [],
        }
        DECISION_JOURNAL.parent.mkdir(parents=True, exist_ok=True)
        with open(DECISION_JOURNAL, "a") as f:
            f.write(json.dumps(entry) + "\n")
    except Exception:
        pass


# Singleton
mem = GenesisMemory()


if __name__ == "__main__":
    import sys
    args = sys.argv[1:]
    cmd = args[0] if args else "status"

    if cmd == "status":
        print(mem.status())
    elif cmd == "search" and len(args) > 1:
        q = " ".join(args[1:])
        results = mem.search(q)
        for r in results:
            print(f"[{r['id']}] {r['category']} · {r['created_at'][:16]} · {r['source']}")
            print(f"  {r['content'][:120]}\n")
    elif cmd == "recent":
        n = int(args[1]) if len(args) > 1 else 10
        for r in mem.recent(n):
            print(f"[{r['id']}] {r['category']} · {r['created_at'][:16]} · {r['content'][:80]}")
    elif cmd == "ingest":
        count = mem.ingest_stream()
        print(f"Ingested {count} events from nerve stream")
    elif cmd == "context" and len(args) > 1:
        print(mem.context_for(" ".join(args[1:])))
    elif cmd == "broadcast":
        path = mem.broadcast_core_memories()
        cores = mem.core_memories()
        print(f"Broadcast {len(cores)} core memories to {path}")
    elif cmd == "save-core" and len(args) > 2:
        cat = args[1]
        content = " ".join(args[2:])
        mid = mem.save_core(cat, content)
        print(f"Saved core memory [{mid}]: {content[:80]}")
    else:
        print("Usage: genesis_memory.py [status|search <q>|recent [n]|ingest|context <topic>|broadcast|save-core <cat> <content>]")
