#!/usr/bin/env python3
"""
Migration: genesis_memory.db v1 → v2
Adds structured memory columns, memory_edges, memory_conflicts tables.
Idempotent — safe to run multiple times.
"""

import sqlite3
import shutil
import os
import sys
from datetime import datetime

DB_PATH = os.path.expanduser("~/AI/memory/genesis_memory.db")
BACKUP_PATH = os.path.expanduser("~/AI/memory/genesis_memory.db.backup_v1")

CATEGORY_TO_TYPE = {
    "fact": "fact",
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
}

SOURCE_TO_SURFACE = {
    "brain": "cli",
    "genesis": "cli",
    "founder": "manual",
    "telegram": "telegram",
    "hand": "manual",
    "mind": "cli",
    "os": "cli",
    "aos_core": "cli",
    "app": "cli",
    "channel": "cli",
    "consolidation": "cli",
    "consultant_extraction": "cli",
    "contractor": "cli",
    "factory": "cli",
    "message_handler": "cli",
    "pillar_1": "cli",
    "pillar_2": "cli",
    "pulse": "cli",
    "research_pipeline": "cli",
    "system": "cli",
}


def column_exists(cursor, table, column):
    cursor.execute(f"PRAGMA table_info({table})")
    return any(row[1] == column for row in cursor.fetchall())


def table_exists(cursor, table):
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,))
    return cursor.fetchone() is not None


def main():
    if not os.path.exists(DB_PATH):
        print(f"ERROR: Database not found at {DB_PATH}")
        sys.exit(1)

    # Step 1: Backup
    print("Step 1: Backing up database...")
    if not os.path.exists(BACKUP_PATH):
        shutil.copy2(DB_PATH, BACKUP_PATH)
        print(f"  Backup created at {BACKUP_PATH}")
    else:
        print(f"  Backup already exists at {BACKUP_PATH}, skipping.")

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    cur = conn.cursor()

    # Step 2: Add new columns to memories
    new_columns = [
        ("type", "TEXT DEFAULT NULL"),
        ("subject", "TEXT DEFAULT ''"),
        ("confidence", "REAL DEFAULT 1.0"),
        ("status", "TEXT DEFAULT 'active'"),
        ("supersedes", "TEXT DEFAULT NULL"),
        ("superseded_by", "TEXT DEFAULT NULL"),
        ("source_surface", "TEXT DEFAULT ''"),
        ("updated_at", "TEXT DEFAULT ''"),
        ("decay_eligible", "BOOLEAN DEFAULT 1"),
    ]

    print("Step 2: Adding new columns to memories table...")
    added = 0
    for col_name, col_def in new_columns:
        if not column_exists(cur, "memories", col_name):
            cur.execute(f"ALTER TABLE memories ADD COLUMN {col_name} {col_def}")
            print(f"  Added column: {col_name}")
            added += 1
        else:
            print(f"  Column already exists: {col_name}")
    conn.commit()
    print(f"  {added} columns added.")

    # Step 3: Populate type from category mapping
    print("Step 3: Populating type from category mapping...")
    cur.execute("SELECT COUNT(*) FROM memories WHERE type IS NULL")
    null_count = cur.fetchone()[0]
    if null_count > 0:
        for category, mem_type in CATEGORY_TO_TYPE.items():
            cur.execute("UPDATE memories SET type = ? WHERE category = ? AND type IS NULL", (mem_type, category))
        # Catch any unmapped categories
        cur.execute("UPDATE memories SET type = 'fact' WHERE type IS NULL")
        conn.commit()
        print(f"  Populated type for {null_count} rows.")
    else:
        print("  All rows already have type set.")

    # Step 4: Set status based on memory_meta.archived
    print("Step 4: Setting status field...")
    cur.execute("SELECT COUNT(*) FROM memories WHERE status = 'active' OR status IS NULL")
    cur.execute("""
        UPDATE memories SET status = 'decayed'
        WHERE id IN (SELECT memory_id FROM memory_meta WHERE archived = 1)
        AND status != 'decayed'
    """)
    decayed = cur.rowcount
    conn.commit()
    print(f"  Set {decayed} archived memories to status='decayed'.")

    # Step 5: Set updated_at = created_at where empty
    print("Step 5: Setting updated_at...")
    cur.execute("UPDATE memories SET updated_at = created_at WHERE updated_at = '' OR updated_at IS NULL")
    updated = cur.rowcount
    conn.commit()
    print(f"  Set updated_at for {updated} rows.")

    # Step 6: Set source_surface from source
    print("Step 6: Setting source_surface...")
    cur.execute("SELECT COUNT(*) FROM memories WHERE source_surface = '' OR source_surface IS NULL")
    empty_surface = cur.fetchone()[0]
    if empty_surface > 0:
        for source, surface in SOURCE_TO_SURFACE.items():
            cur.execute("UPDATE memories SET source_surface = ? WHERE source = ? AND (source_surface = '' OR source_surface IS NULL)", (surface, source))
        # Default unmapped to cli
        cur.execute("UPDATE memories SET source_surface = 'cli' WHERE source_surface = '' OR source_surface IS NULL")
        conn.commit()
        print(f"  Populated source_surface for {empty_surface} rows.")
    else:
        print("  All rows already have source_surface set.")

    # Step 7: Set decay_eligible = 0 for events
    print("Step 7: Setting decay_eligible...")
    cur.execute("UPDATE memories SET decay_eligible = 0 WHERE type = 'event' AND decay_eligible != 0")
    decay_updated = cur.rowcount
    conn.commit()
    print(f"  Set decay_eligible=0 for {decay_updated} event memories.")

    # Step 8: Create new tables
    print("Step 8: Creating new tables...")
    if not table_exists(cur, "memory_edges"):
        cur.execute("""
            CREATE TABLE memory_edges (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                from_id INTEGER NOT NULL,
                to_id INTEGER NOT NULL,
                relation TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (from_id) REFERENCES memories(id),
                FOREIGN KEY (to_id) REFERENCES memories(id)
            )
        """)
        print("  Created memory_edges table.")
    else:
        print("  memory_edges already exists.")

    if not table_exists(cur, "memory_conflicts"):
        cur.execute("""
            CREATE TABLE memory_conflicts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                memory_a INTEGER NOT NULL,
                memory_b INTEGER NOT NULL,
                resolution TEXT DEFAULT 'pending',
                resolved_by TEXT DEFAULT '',
                rationale TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                resolved_at TEXT DEFAULT '',
                FOREIGN KEY (memory_a) REFERENCES memories(id),
                FOREIGN KEY (memory_b) REFERENCES memories(id)
            )
        """)
        print("  Created memory_conflicts table.")
    else:
        print("  memory_conflicts already exists.")
    conn.commit()

    # Step 9: Create indexes
    print("Step 9: Creating indexes...")
    indexes = [
        ("idx_edges_from", "memory_edges(from_id)"),
        ("idx_edges_to", "memory_edges(to_id)"),
        ("idx_edges_relation", "memory_edges(relation)"),
        ("idx_conflicts_a", "memory_conflicts(memory_a)"),
        ("idx_conflicts_b", "memory_conflicts(memory_b)"),
        ("idx_conflicts_resolution", "memory_conflicts(resolution)"),
        ("idx_memories_type", "memories(type)"),
        ("idx_memories_status", "memories(status)"),
        ("idx_memories_subject", "memories(subject)"),
    ]
    for idx_name, idx_def in indexes:
        try:
            cur.execute(f"CREATE INDEX IF NOT EXISTS {idx_name} ON {idx_def}")
            print(f"  Index: {idx_name}")
        except sqlite3.OperationalError as e:
            print(f"  Index {idx_name} skipped: {e}")
    conn.commit()

    # Step 10: Rebuild FTS5 to include type column
    print("Step 10: Rebuilding FTS5 index with type column...")
    # Check if FTS already has the type column by looking at its schema
    cur.execute("SELECT sql FROM sqlite_master WHERE name='memories_fts'")
    fts_schema = cur.fetchone()
    needs_fts_rebuild = fts_schema and "type" not in fts_schema[0]

    if needs_fts_rebuild:
        # Drop old triggers
        for trigger in ["memories_ai", "memories_ad", "memories_au"]:
            cur.execute(f"DROP TRIGGER IF EXISTS {trigger}")

        # Drop old FTS table
        cur.execute("DROP TABLE IF EXISTS memories_fts")

        # Create new FTS with type column
        cur.execute("""
            CREATE VIRTUAL TABLE memories_fts USING fts5(
                content, category, source, tags, type,
                content='memories',
                content_rowid='id'
            )
        """)

        # Recreate triggers with type column
        cur.execute("""
            CREATE TRIGGER memories_ai AFTER INSERT ON memories BEGIN
                INSERT INTO memories_fts(rowid, content, category, source, tags, type)
                VALUES (new.id, new.content, new.category, new.source, new.tags, new.type);
            END
        """)
        cur.execute("""
            CREATE TRIGGER memories_ad AFTER DELETE ON memories BEGIN
                INSERT INTO memories_fts(memories_fts, rowid, content, category, source, tags, type)
                VALUES ('delete', old.id, old.content, old.category, old.source, old.tags, old.type);
            END
        """)
        cur.execute("""
            CREATE TRIGGER memories_au AFTER UPDATE ON memories BEGIN
                INSERT INTO memories_fts(memories_fts, rowid, content, category, source, tags, type)
                VALUES ('delete', old.id, old.content, old.category, old.source, old.tags, old.type);
                INSERT INTO memories_fts(rowid, content, category, source, tags, type)
                VALUES (new.id, new.content, new.category, new.source, new.tags, new.type);
            END
        """)

        # Populate FTS from existing data
        cur.execute("""
            INSERT INTO memories_fts(rowid, content, category, source, tags, type)
            SELECT id, content, category, source, tags, type FROM memories
        """)
        conn.commit()
        print("  FTS5 rebuilt with type column and triggers recreated.")
    else:
        print("  FTS5 already includes type column, skipping rebuild.")

    # Final stats
    print("\n=== MIGRATION COMPLETE ===\n")

    cur.execute("SELECT COUNT(*) FROM memories")
    total = cur.fetchone()[0]
    print(f"Total memories: {total}")

    cur.execute("SELECT COUNT(*) FROM memories WHERE type IS NOT NULL")
    typed = cur.fetchone()[0]
    print(f"Memories with type set: {typed}")

    cur.execute("SELECT type, COUNT(*) FROM memories GROUP BY type ORDER BY COUNT(*) DESC")
    print("\nType distribution:")
    for row in cur.fetchall():
        print(f"  {row[0]}: {row[1]}")

    cur.execute("SELECT status, COUNT(*) FROM memories GROUP BY status")
    print("\nStatus distribution:")
    for row in cur.fetchall():
        print(f"  {row[0]}: {row[1]}")

    cur.execute("SELECT source_surface, COUNT(*) FROM memories GROUP BY source_surface")
    print("\nSource surface distribution:")
    for row in cur.fetchall():
        print(f"  {row[0]}: {row[1]}")

    cur.execute("SELECT COUNT(*) FROM memory_edges")
    print(f"\nMemory edges: {cur.fetchone()[0]}")

    cur.execute("SELECT COUNT(*) FROM memory_conflicts")
    print(f"Memory conflicts: {cur.fetchone()[0]}")

    conn.close()
    print("\nDone.")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\nFATAL ERROR: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
