#!/usr/bin/env python3
"""
Memory Reconciler — Write-time conflict detection and resolution for Genesis memory.

Sits between callers and genesis_memory.db. When new memory is written, checks for
conflicts with existing memories before inserting. Handles supersession, edges,
conflicts, and decay.

Usage:
    from core.memory_reconciler import reconciler

    mid, conflicts = reconciler.write(
        content="Founder prefers dark mode",
        type="preference",
        subject="ui_theme",
        tags=["ui", "preference"]
    )

Storage: ~/AI/memory/genesis_memory.db
"""

import json
import re
import sqlite3
import threading
from datetime import datetime, timedelta
from pathlib import Path

DB_PATH = Path.home() / "AI" / "memory" / "genesis_memory.db"

_lock = threading.Lock()

# Stopwords for similarity computation
STOPWORDS = frozenset({
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "could",
    "should", "may", "might", "shall", "can", "need", "dare", "ought",
    "to", "of", "in", "for", "on", "with", "at", "by", "from", "as",
    "into", "through", "during", "before", "after", "above", "below",
    "between", "out", "off", "over", "under", "again", "further", "then",
    "once", "and", "but", "or", "nor", "not", "so", "yet", "both",
    "each", "few", "more", "most", "other", "some", "such", "no",
    "only", "own", "same", "than", "too", "very", "just", "because",
    "if", "when", "where", "how", "what", "which", "who", "whom",
    "this", "that", "these", "those", "it", "its", "he", "she", "they",
    "them", "his", "her", "their", "we", "our", "you", "your", "i", "me",
})

# Contradiction signal pairs — if old has one and new has the other, flag conflict
CONTRADICTION_PAIRS = [
    ({"prefers", "likes", "wants", "uses", "enabled", "active", "yes", "true", "light", "always"},
     {"dislikes", "hates", "avoids", "disabled", "inactive", "no", "false", "dark", "never"}),
    ({"before", "old", "previous", "formerly", "was"},
     {"after", "new", "current", "now", "is"}),
]


def _tokenize(text):
    """Tokenize text into meaningful lowercase words, stripping stopwords."""
    words = re.findall(r'[a-z0-9]+', text.lower())
    return {w for w in words if w not in STOPWORDS and len(w) > 1}


def _jaccard(set_a, set_b):
    """Jaccard similarity between two sets."""
    if not set_a or not set_b:
        return 0.0
    intersection = set_a & set_b
    union = set_a | set_b
    return len(intersection) / len(union)


def _detect_contradiction(old_tokens, new_tokens):
    """Check if two token sets contain contradictory signals."""
    for group_a, group_b in CONTRADICTION_PAIRS:
        old_in_a = bool(old_tokens & group_a)
        old_in_b = bool(old_tokens & group_b)
        new_in_a = bool(new_tokens & group_a)
        new_in_b = bool(new_tokens & group_b)
        if (old_in_a and new_in_b) or (old_in_b and new_in_a):
            return True
    return False


def _get_db(db_path=None):
    """Get a database connection with WAL mode."""
    path = db_path or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def _ensure_schema(conn):
    """Add reconciler columns and tables if they don't exist. Non-destructive migration."""
    # Create base tables if this is a fresh database
    conn.execute("""
        CREATE TABLE IF NOT EXISTS memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL,
            content TEXT NOT NULL,
            source TEXT DEFAULT 'genesis',
            tags TEXT DEFAULT '',
            meta TEXT DEFAULT '{}',
            created_at TEXT NOT NULL,
            stream_t TEXT DEFAULT ''
        )
    """)
    conn.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
            content, category, source, tags,
            content='memories',
            content_rowid='id'
        )
    """)
    conn.execute("""
        CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories BEGIN
            INSERT INTO memories_fts(rowid, content, category, source, tags)
            VALUES (new.id, new.content, new.category, new.source, new.tags);
        END
    """)
    conn.execute("""
        CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories BEGIN
            INSERT INTO memories_fts(memories_fts, rowid, content, category, source, tags)
            VALUES ('delete', old.id, old.content, old.category, old.source, old.tags);
        END
    """)
    conn.execute("""
        CREATE TRIGGER IF NOT EXISTS memories_au AFTER UPDATE ON memories BEGIN
            INSERT INTO memories_fts(memories_fts, rowid, content, category, source, tags)
            VALUES ('delete', old.id, old.content, old.category, old.source, old.tags);
            INSERT INTO memories_fts(rowid, content, category, source, tags)
            VALUES (new.id, new.content, new.category, new.source, new.tags);
        END
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS memory_meta (
            memory_id INTEGER PRIMARY KEY,
            promoted BOOLEAN DEFAULT 0,
            archived BOOLEAN DEFAULT 0,
            recall_count INTEGER DEFAULT 0,
            last_recalled_at TEXT,
            consolidated_into INTEGER,
            FOREIGN KEY (memory_id) REFERENCES memories(id)
        )
    """)
    conn.commit()

    # Check which columns already exist on memories
    existing_cols = {row[1] for row in conn.execute("PRAGMA table_info(memories)").fetchall()}

    new_columns = {
        "type": "TEXT DEFAULT 'fact'",
        "subject": "TEXT DEFAULT ''",
        "confidence": "REAL DEFAULT 1.0",
        "status": "TEXT DEFAULT 'active'",
        "supersedes": "INTEGER",
        "superseded_by": "INTEGER",
        "source_surface": "TEXT DEFAULT 'cli'",
        "updated_at": "TEXT",
        "decay_eligible": "BOOLEAN DEFAULT 1",
    }
    for col, definition in new_columns.items():
        if col not in existing_cols:
            conn.execute(f"ALTER TABLE memories ADD COLUMN {col} {definition}")

    # Commit column additions before creating tables/indexes
    conn.commit()

    # Create tables if they don't exist
    conn.execute("""
        CREATE TABLE IF NOT EXISTS memory_edges (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            from_id INTEGER NOT NULL,
            to_id INTEGER NOT NULL,
            relation TEXT NOT NULL,
            created_at TEXT NOT NULL,
            meta TEXT DEFAULT '{}',
            FOREIGN KEY (from_id) REFERENCES memories(id),
            FOREIGN KEY (to_id) REFERENCES memories(id)
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS memory_conflicts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            memory_a INTEGER NOT NULL,
            memory_b INTEGER NOT NULL,
            conflict_type TEXT NOT NULL DEFAULT 'unknown',
            status TEXT DEFAULT 'pending',
            resolution TEXT,
            resolved_by TEXT,
            rationale TEXT,
            created_at TEXT NOT NULL,
            resolved_at TEXT,
            FOREIGN KEY (memory_a) REFERENCES memories(id),
            FOREIGN KEY (memory_b) REFERENCES memories(id)
        )
    """)

    # Migrate memory_conflicts if it exists but lacks columns
    mc_cols = {row[1] for row in conn.execute("PRAGMA table_info(memory_conflicts)").fetchall()}
    mc_new = {
        "conflict_type": "TEXT NOT NULL DEFAULT 'unknown'",
        "status": "TEXT DEFAULT 'pending'",
    }
    for col, definition in mc_new.items():
        if col not in mc_cols:
            conn.execute(f"ALTER TABLE memory_conflicts ADD COLUMN {col} {definition}")

    conn.commit()

    # Create indexes (all columns now guaranteed to exist)
    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_memories_subject ON memories(subject)",
        "CREATE INDEX IF NOT EXISTS idx_memories_type ON memories(type)",
        "CREATE INDEX IF NOT EXISTS idx_memories_status ON memories(status)",
        "CREATE INDEX IF NOT EXISTS idx_memory_edges_from ON memory_edges(from_id)",
        "CREATE INDEX IF NOT EXISTS idx_memory_edges_to ON memory_edges(to_id)",
        "CREATE INDEX IF NOT EXISTS idx_memory_conflicts_status ON memory_conflicts(status)",
    ]:
        conn.execute(idx_sql)

    conn.commit()


class MemoryReconciler:

    def __init__(self, db_path=None):
        self._db_path = Path(db_path) if db_path else DB_PATH
        conn = _get_db(self._db_path)
        try:
            _ensure_schema(conn)
        finally:
            conn.close()

    def _conn(self):
        return _get_db(self._db_path)

    def write(self, content, type='fact', subject='', tags=None, source_surface='cli',
              meta=None, confidence=1.0, decay_eligible=True):
        """
        Write a memory with reconciliation.

        1. Search existing memories for potential conflicts (FTS5 + subject match)
        2. If conflict found:
           a. Same subject + same type + high similarity -> auto-supersede old with new
           b. Same subject + different type -> create edge (refines/supports)
           c. Contradictory content detected -> mark both as 'contested', log conflict
        3. If no conflict -> insert normally

        Returns: (memory_id, conflicts_found: list)
        """
        tag_str = ",".join(tags) if tags else ""
        meta_str = json.dumps(meta) if meta else "{}"
        now = datetime.now().isoformat()
        conflicts_found = []

        with _lock:
            conn = self._conn()
            try:
                # Step 1: Find candidates via FTS5
                candidates = self._find_candidates(conn, content, subject)

                new_tokens = _tokenize(content)

                # Step 2: Analyze each candidate
                supersede_target = None
                edges_to_create = []

                for cand in candidates:
                    cand_tokens = _tokenize(cand["content"])
                    similarity = _jaccard(new_tokens, cand_tokens)

                    if similarity < 0.4:
                        continue

                    same_subject = (subject and cand["subject"]
                                    and subject.lower().strip() == cand["subject"].lower().strip())
                    same_type = (type == cand["type"])

                    # Check contradiction FIRST — takes priority over supersession
                    if same_subject and _detect_contradiction(cand_tokens, new_tokens):
                        conflicts_found.append({
                            "type": "contradiction",
                            "existing_id": cand["id"],
                            "existing_content": cand["content"],
                            "similarity": round(similarity, 3),
                        })

                    elif same_subject and same_type and similarity >= 0.6:
                        # Check time gap — only supersede if >1 hour apart
                        try:
                            old_time = datetime.fromisoformat(cand["created_at"])
                            if (datetime.now() - old_time) > timedelta(hours=1):
                                supersede_target = cand
                        except (ValueError, TypeError):
                            supersede_target = cand

                    elif same_subject and not same_type and similarity >= 0.4:
                        # Complementary — different type, same subject
                        edges_to_create.append({
                            "from_id": cand["id"],
                            "relation": "refines",
                        })

                # Step 3: Insert the new memory
                cur = conn.execute(
                    "INSERT INTO memories "
                    "(category, content, source, tags, meta, created_at, stream_t, "
                    " type, subject, confidence, status, source_surface, updated_at, decay_eligible) "
                    "VALUES (?, ?, ?, ?, ?, ?, '', ?, ?, ?, ?, ?, ?, ?)",
                    (type, content, "genesis", tag_str, meta_str, now,
                     type, subject, confidence,
                     "contested" if conflicts_found else "active",
                     source_surface, now, 1 if decay_eligible else 0)
                )
                new_id = cur.lastrowid

                # Handle supersession
                if supersede_target and not conflicts_found:
                    self._do_supersede(conn, supersede_target["id"], new_id,
                                      rationale="auto-superseded: high similarity, same subject+type")

                # Handle edges
                for edge in edges_to_create:
                    conn.execute(
                        "INSERT INTO memory_edges (from_id, to_id, relation, created_at) "
                        "VALUES (?, ?, ?, ?)",
                        (edge["from_id"], new_id, edge["relation"], now)
                    )

                # Log conflicts
                for conflict in conflicts_found:
                    conn.execute(
                        "INSERT INTO memory_conflicts "
                        "(memory_a, memory_b, conflict_type, status, created_at) "
                        "VALUES (?, ?, ?, 'pending', ?)",
                        (conflict["existing_id"], new_id, conflict["type"], now)
                    )
                    # Mark existing memory as contested too
                    conn.execute(
                        "UPDATE memories SET status = 'contested', updated_at = ? WHERE id = ?",
                        (now, conflict["existing_id"])
                    )

                # Log auto-resolutions to memory_conflicts as well
                if supersede_target and not conflicts_found:
                    conn.execute(
                        "INSERT INTO memory_conflicts "
                        "(memory_a, memory_b, conflict_type, status, resolution, "
                        " resolved_by, rationale, created_at, resolved_at) "
                        "VALUES (?, ?, 'supersession', 'resolved', 'auto-superseded', "
                        " 'reconciler', 'high similarity, same subject+type', ?, ?)",
                        (supersede_target["id"], new_id, now, now)
                    )

                conn.commit()
                return new_id, conflicts_found

            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _find_candidates(self, conn, content, subject):
        """Find candidate memories via FTS5 and optional subject match."""
        candidates = []

        # Extract key terms for FTS query
        tokens = _tokenize(content)
        if not tokens:
            return candidates

        # Use top meaningful words for FTS search (limit to 8 to keep query reasonable)
        search_terms = sorted(tokens, key=len, reverse=True)[:8]
        fts_query = " OR ".join(search_terms)

        try:
            rows = conn.execute(
                "SELECT m.* FROM memories_fts f "
                "JOIN memories m ON m.id = f.rowid "
                "WHERE memories_fts MATCH ? "
                "AND m.status IN ('active', 'contested') "
                "ORDER BY rank LIMIT 10",
                (fts_query,)
            ).fetchall()
            candidates = [dict(r) for r in rows]
        except Exception:
            # FTS query failed — fall back to subject match
            pass

        # If subject provided, also search by subject directly
        if subject:
            try:
                subj_rows = conn.execute(
                    "SELECT * FROM memories WHERE subject = ? AND status IN ('active', 'contested') "
                    "ORDER BY created_at DESC LIMIT 10",
                    (subject,)
                ).fetchall()
                existing_ids = {c["id"] for c in candidates}
                for r in subj_rows:
                    if r["id"] not in existing_ids:
                        candidates.append(dict(r))
            except Exception:
                pass

        return candidates

    def _do_supersede(self, conn, old_id, new_id, rationale=''):
        """Internal supersession — updates both records."""
        now = datetime.now().isoformat()
        conn.execute(
            "UPDATE memories SET status = 'superseded', superseded_by = ?, updated_at = ? "
            "WHERE id = ?",
            (new_id, now, old_id)
        )
        conn.execute(
            "UPDATE memories SET supersedes = ?, updated_at = ? WHERE id = ?",
            (old_id, now, new_id)
        )

    def supersede(self, old_id, new_id, rationale=''):
        """Explicitly mark old_id as superseded by new_id. Updates both records."""
        now = datetime.now().isoformat()
        with _lock:
            conn = self._conn()
            try:
                self._do_supersede(conn, old_id, new_id, rationale)
                # Log it
                conn.execute(
                    "INSERT INTO memory_conflicts "
                    "(memory_a, memory_b, conflict_type, status, resolution, "
                    " resolved_by, rationale, created_at, resolved_at) "
                    "VALUES (?, ?, 'supersession', 'resolved', 'explicit-supersede', "
                    " 'genesis', ?, ?, ?)",
                    (old_id, new_id, rationale, now, now)
                )
                conn.commit()
            finally:
                conn.close()

    def resolve_conflict(self, conflict_id, resolution, resolved_by='genesis', rationale=''):
        """Resolve a pending conflict."""
        now = datetime.now().isoformat()
        with _lock:
            conn = self._conn()
            try:
                conn.execute(
                    "UPDATE memory_conflicts SET status = 'resolved', resolution = ?, "
                    "resolved_by = ?, rationale = ?, resolved_at = ? WHERE id = ?",
                    (resolution, resolved_by, rationale, now, conflict_id)
                )
                # If resolution specifies which memory wins, update statuses
                conflict = conn.execute(
                    "SELECT memory_a, memory_b FROM memory_conflicts WHERE id = ?",
                    (conflict_id,)
                ).fetchone()
                if conflict and resolution in ('keep_a', 'keep_b', 'keep_both'):
                    if resolution == 'keep_a':
                        conn.execute("UPDATE memories SET status = 'active', updated_at = ? WHERE id = ?",
                                     (now, conflict["memory_a"]))
                        conn.execute("UPDATE memories SET status = 'superseded', superseded_by = ?, updated_at = ? WHERE id = ?",
                                     (conflict["memory_a"], now, conflict["memory_b"]))
                    elif resolution == 'keep_b':
                        conn.execute("UPDATE memories SET status = 'active', updated_at = ? WHERE id = ?",
                                     (now, conflict["memory_b"]))
                        conn.execute("UPDATE memories SET status = 'superseded', superseded_by = ?, updated_at = ? WHERE id = ?",
                                     (conflict["memory_b"], now, conflict["memory_a"]))
                    elif resolution == 'keep_both':
                        conn.execute("UPDATE memories SET status = 'active', updated_at = ? WHERE id = ?",
                                     (now, conflict["memory_a"]))
                        conn.execute("UPDATE memories SET status = 'active', updated_at = ? WHERE id = ?",
                                     (now, conflict["memory_b"]))
                conn.commit()
            finally:
                conn.close()

    def add_edge(self, from_id, to_id, relation):
        """Add a relationship edge between two memories."""
        now = datetime.now().isoformat()
        with _lock:
            conn = self._conn()
            try:
                conn.execute(
                    "INSERT INTO memory_edges (from_id, to_id, relation, created_at) "
                    "VALUES (?, ?, ?, ?)",
                    (from_id, to_id, relation, now)
                )
                conn.commit()
            finally:
                conn.close()

    def pending_conflicts(self):
        """Return all unresolved conflicts for surfacing to user/Genesis."""
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT mc.*, "
                "ma.content as content_a, ma.subject as subject_a, ma.type as type_a, "
                "mb.content as content_b, mb.subject as subject_b, mb.type as type_b "
                "FROM memory_conflicts mc "
                "JOIN memories ma ON ma.id = mc.memory_a "
                "JOIN memories mb ON mb.id = mc.memory_b "
                "WHERE mc.status = 'pending' "
                "ORDER BY mc.created_at DESC",
                ()
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def decay_pass(self):
        """
        Run decay on eligible memories.
        - Facts older than 30 days with no recall: confidence -= 0.1
        - Facts older than 90 days with no recall: confidence -= 0.3
        - Anything below 0.2 confidence: status -> 'decayed'
        Returns: (decayed_count, reduced_count)
        """
        now = datetime.now()
        threshold_30 = (now - timedelta(days=30)).isoformat()
        threshold_90 = (now - timedelta(days=90)).isoformat()

        with _lock:
            conn = self._conn()
            try:
                # 90-day decay (apply first so we don't double-decay)
                conn.execute(
                    "UPDATE memories SET confidence = MAX(confidence - 0.3, 0.0), updated_at = ? "
                    "WHERE decay_eligible = 1 AND status = 'active' "
                    "AND created_at < ? "
                    "AND id NOT IN (SELECT memory_id FROM memory_meta WHERE recall_count > 0) ",
                    (now.isoformat(), threshold_90)
                )
                count_90 = conn.execute("SELECT changes()").fetchone()[0]

                # 30-day decay (exclude those already hit by 90-day)
                conn.execute(
                    "UPDATE memories SET confidence = MAX(confidence - 0.1, 0.0), updated_at = ? "
                    "WHERE decay_eligible = 1 AND status = 'active' "
                    "AND created_at < ? AND created_at >= ? "
                    "AND id NOT IN (SELECT memory_id FROM memory_meta WHERE recall_count > 0) ",
                    (now.isoformat(), threshold_30, threshold_90)
                )
                count_30 = conn.execute("SELECT changes()").fetchone()[0]

                # Mark anything below 0.2 as decayed
                conn.execute(
                    "UPDATE memories SET status = 'decayed', updated_at = ? "
                    "WHERE status = 'active' AND confidence < 0.2",
                    (now.isoformat(),)
                )
                decayed = conn.execute("SELECT changes()").fetchone()[0]

                conn.commit()
                return decayed, count_30 + count_90

            finally:
                conn.close()

    def find_similar(self, content, threshold=0.6, limit=5):
        """Find memories similar to given content using FTS5 scoring + Jaccard."""
        tokens = _tokenize(content)
        if not tokens:
            return []

        search_terms = sorted(tokens, key=len, reverse=True)[:8]
        fts_query = " OR ".join(search_terms)

        conn = self._conn()
        try:
            try:
                rows = conn.execute(
                    "SELECT m.* FROM memories_fts f "
                    "JOIN memories m ON m.id = f.rowid "
                    "WHERE memories_fts MATCH ? "
                    "AND m.status IN ('active', 'contested') "
                    "ORDER BY rank LIMIT 20",
                    (fts_query,)
                ).fetchall()
            except Exception:
                return []

            results = []
            for r in rows:
                row_tokens = _tokenize(r["content"])
                sim = _jaccard(tokens, row_tokens)
                if sim >= threshold:
                    entry = dict(r)
                    entry["similarity"] = round(sim, 3)
                    results.append(entry)

            results.sort(key=lambda x: x["similarity"], reverse=True)
            return results[:limit]
        finally:
            conn.close()


# Singleton
reconciler = MemoryReconciler()


if __name__ == "__main__":
    import os
    import tempfile

    print("=== Memory Reconciler Self-Test ===\n")

    # Use a temporary database for testing
    test_db = Path(tempfile.mkdtemp()) / "test_memory.db"
    print(f"Test DB: {test_db}")

    r = MemoryReconciler(db_path=str(test_db))

    # Test 1: Basic write with no conflicts
    mid1, conflicts1 = r.write(
        content="Founder prefers dark mode for all UI",
        type="preference",
        subject="ui_theme",
        tags=["ui", "preference"],
        source_surface="cli"
    )
    print(f"[Test 1] Basic write: id={mid1}, conflicts={len(conflicts1)} (expected 0)")
    assert len(conflicts1) == 0, "Expected no conflicts on first write"

    # Test 2: Write contradictory memory (same subject, contradictory content)
    # Need to backdate the first memory so time gap > 1 hour
    conn = _get_db(test_db)
    old_time = (datetime.now() - timedelta(hours=2)).isoformat()
    conn.execute("UPDATE memories SET created_at = ? WHERE id = ?", (old_time, mid1))
    conn.commit()
    conn.close()

    mid2, conflicts2 = r.write(
        content="Founder prefers light mode for all UI",
        type="preference",
        subject="ui_theme",
        tags=["ui", "preference"],
        source_surface="cli"
    )
    print(f"[Test 2] Contradictory write: id={mid2}, conflicts={len(conflicts2)} (expected 1)")
    assert len(conflicts2) >= 1, "Expected at least 1 conflict for contradictory content"
    print(f"         Conflict type: {conflicts2[0]['type']}")

    # Test 3: Check pending conflicts
    pending = r.pending_conflicts()
    print(f"[Test 3] Pending conflicts: {len(pending)} (expected 1)")
    assert len(pending) >= 1, "Expected at least 1 pending conflict"

    # Test 4: Resolve conflict
    r.resolve_conflict(pending[0]["id"], resolution="keep_b",
                       resolved_by="founder", rationale="Changed preference")
    pending_after = r.pending_conflicts()
    print(f"[Test 4] After resolution, pending: {len(pending_after)} (expected 0)")
    assert len(pending_after) == 0, "Expected 0 pending conflicts after resolution"

    # Test 5: Supersession (same subject, same type, high similarity, >1hr gap)
    mid3, conflicts3 = r.write(
        content="Genesis architecture uses SQLite for all persistence",
        type="fact",
        subject="architecture_db",
        tags=["architecture"],
        source_surface="cli"
    )
    # Backdate
    conn = _get_db(test_db)
    conn.execute("UPDATE memories SET created_at = ? WHERE id = ?",
                 ((datetime.now() - timedelta(hours=3)).isoformat(), mid3))
    conn.commit()
    conn.close()

    mid4, conflicts4 = r.write(
        content="Genesis architecture uses SQLite for all persistence and memory",
        type="fact",
        subject="architecture_db",
        tags=["architecture"],
        source_surface="cli"
    )
    print(f"[Test 5] Supersession: id={mid4}, conflicts={len(conflicts4)} (expected 0)")
    # Verify old one is superseded
    conn = _get_db(test_db)
    old_row = conn.execute("SELECT status, superseded_by FROM memories WHERE id = ?", (mid3,)).fetchone()
    conn.close()
    print(f"         Old memory status: {old_row['status']} (expected superseded)")
    assert old_row["status"] == "superseded", "Expected old memory to be superseded"
    assert old_row["superseded_by"] == mid4, "Expected superseded_by to point to new memory"

    # Test 6: Edge creation (same subject, different type, overlapping content)
    mid5, conflicts5 = r.write(
        content="Genesis architecture decided to use SQLite for all persistence and memory storage",
        type="decision",
        subject="architecture_db",
        tags=["architecture", "decision"],
        source_surface="cli"
    )
    conn = _get_db(test_db)
    edges = conn.execute("SELECT * FROM memory_edges WHERE to_id = ?", (mid5,)).fetchall()
    conn.close()
    print(f"[Test 6] Edge creation: id={mid5}, edges={len(edges)} (expected >= 1)")
    assert len(edges) >= 1, "Expected at least 1 edge for complementary memory"

    # Test 7: find_similar
    similar = r.find_similar("SQLite persistence architecture", threshold=0.3)
    print(f"[Test 7] Find similar: found {len(similar)} (expected >= 1)")
    assert len(similar) >= 1, "Expected to find similar memories"

    # Test 8: Decay pass (no old-enough memories to decay, but should run clean)
    decayed, reduced = r.decay_pass()
    print(f"[Test 8] Decay pass: decayed={decayed}, reduced={reduced}")

    # Test 9: Explicit supersede
    mid6, _ = r.write(content="Test memory A", type="fact", subject="test_supersede")
    mid7, _ = r.write(content="Test memory B replaces A", type="fact", subject="test_supersede_b")
    r.supersede(mid6, mid7, rationale="manual test")
    conn = _get_db(test_db)
    check = conn.execute("SELECT status FROM memories WHERE id = ?", (mid6,)).fetchone()
    conn.close()
    print(f"[Test 9] Explicit supersede: old status={check['status']} (expected superseded)")
    assert check["status"] == "superseded"

    # Cleanup
    os.unlink(test_db)
    print(f"\n=== All tests passed ===")
