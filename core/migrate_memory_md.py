#!/usr/bin/env python3
"""
Migrate MEMORY.md markdown files into genesis_memory.db.

Reads all .md files from ~/.claude/projects/-Users-genesis/memory/,
parses YAML frontmatter + body, maps to memory entries, checks for
duplicates via FTS5, and inserts new entries.

Does NOT delete source files — Founder decides.
"""

import os
import sys
import re
import json
import sqlite3
import datetime

SOURCE_DIR = os.path.expanduser("~/.claude/projects/-Users-genesis/memory")
DB_PATH = os.path.expanduser("~/AI/memory/genesis_memory.db")

# Files to skip (index file, not a memory entry)
SKIP_FILES = {"MEMORY.md"}


def parse_frontmatter(text):
    """Parse YAML frontmatter and body from markdown text."""
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)", text, re.DOTALL)
    if not match:
        return {}, text.strip()

    fm_text = match.group(1)
    body = match.group(2).strip()

    # Simple YAML parsing (key: value lines)
    frontmatter = {}
    for line in fm_text.split("\n"):
        line = line.strip()
        if ":" in line:
            key, _, val = line.partition(":")
            frontmatter[key.strip()] = val.strip()

    return frontmatter, body


def classify_file(filename):
    """Map filename to type, subject, category, and decay_eligible."""
    base = filename.replace(".md", "")

    if base.startswith("user_"):
        return "fact", "founder", "identity", 0
    elif base.startswith("feedback_"):
        return "preference", "genesis", "preference", 0
    elif base.startswith("project_"):
        # Extract project name from filename
        project = base.replace("project_", "").replace("_", " ")
        return "fact", project, "project", 1
    elif base.startswith("reference_"):
        return "fact", "genesis", "reference", 1
    else:
        return "fact", "genesis", "general", 1


def derive_tags(filename):
    """Derive tags from filename."""
    base = filename.replace(".md", "")
    parts = base.split("_")
    return ",".join(parts)


def get_file_mtime_iso(filepath):
    """Get file modification time in ISO format."""
    mtime = os.path.getmtime(filepath)
    return datetime.datetime.fromtimestamp(mtime).isoformat()


def keyword_overlap(text1, text2):
    """Calculate keyword overlap ratio between two texts."""
    def keywords(t):
        words = re.findall(r"\w{4,}", t.lower())
        return set(words)

    k1 = keywords(text1)
    k2 = keywords(text2)
    if not k1 or not k2:
        return 0.0
    overlap = k1 & k2
    smaller = min(len(k1), len(k2))
    return len(overlap) / smaller if smaller > 0 else 0.0


def check_duplicate(cursor, content, subject, category):
    """Check if a similar memory already exists using FTS5 search."""
    # Extract significant keywords for FTS search
    words = re.findall(r"\w{5,}", content.lower())
    if not words:
        return False, None

    # Use top 5 most distinctive words for search
    search_words = list(set(words))[:5]
    search_query = " OR ".join(search_words)

    try:
        cursor.execute(
            "SELECT id, content, category FROM memories WHERE id IN "
            "(SELECT rowid FROM memories_fts WHERE memories_fts MATCH ?)",
            (search_query,)
        )
        results = cursor.fetchall()

        for row_id, existing_content, existing_cat in results:
            overlap = keyword_overlap(content, existing_content)
            if overlap > 0.6 and existing_cat == category:
                return True, row_id
    except sqlite3.OperationalError:
        # FTS query issue — fall back to no duplicate
        pass

    return False, None


def main():
    if not os.path.isdir(SOURCE_DIR):
        print(f"ERROR: Source directory not found: {SOURCE_DIR}")
        sys.exit(1)

    if not os.path.isfile(DB_PATH):
        print(f"ERROR: Database not found: {DB_PATH}")
        sys.exit(1)

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Gather all .md files (excluding SKIP_FILES)
    md_files = sorted([
        f for f in os.listdir(SOURCE_DIR)
        if f.endswith(".md") and f not in SKIP_FILES
    ])

    print(f"Found {len(md_files)} memory files to process.\n")

    inserted = 0
    skipped_dup = 0
    skipped_empty = 0
    errors = 0
    report = []

    for filename in md_files:
        filepath = os.path.join(SOURCE_DIR, filename)
        try:
            with open(filepath, "r") as f:
                raw = f.read()

            frontmatter, body = parse_frontmatter(raw)

            if not body.strip():
                print(f"  SKIP (empty body): {filename}")
                skipped_empty += 1
                report.append({"file": filename, "action": "skipped", "reason": "empty body"})
                continue

            mem_type, subject, category, decay_eligible = classify_file(filename)
            tags = derive_tags(filename)
            created_at = get_file_mtime_iso(filepath)

            # Build meta
            meta = json.dumps({
                "migrated_from": "MEMORY.md",
                "original_file": filename,
                "frontmatter_name": frontmatter.get("name", ""),
                "frontmatter_description": frontmatter.get("description", ""),
                "type": mem_type,
                "subject": subject,
                "decay_eligible": decay_eligible,
            })

            # Check for duplicates
            is_dup, dup_id = check_duplicate(cursor, body, subject, category)
            if is_dup:
                print(f"  SKIP (duplicate of id={dup_id}): {filename}")
                skipped_dup += 1
                report.append({"file": filename, "action": "skipped", "reason": f"duplicate of memory id={dup_id}"})
                continue

            # Insert
            cursor.execute(
                """INSERT INTO memories (category, content, source, tags, meta, created_at, stream_t)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (category, body, "manual", tags, meta, created_at, "")
            )
            new_id = cursor.lastrowid
            print(f"  INSERT (id={new_id}): {filename} → category={category}, subject={subject}")
            inserted += 1
            report.append({"file": filename, "action": "inserted", "memory_id": new_id, "category": category, "subject": subject})

        except Exception as e:
            print(f"  ERROR: {filename} → {e}")
            errors += 1
            report.append({"file": filename, "action": "error", "reason": str(e)})

    conn.commit()
    conn.close()

    print(f"\n{'='*50}")
    print(f"MIGRATION REPORT")
    print(f"{'='*50}")
    print(f"Files processed:  {len(md_files)}")
    print(f"Inserted:         {inserted}")
    print(f"Skipped (dup):    {skipped_dup}")
    print(f"Skipped (empty):  {skipped_empty}")
    print(f"Errors:           {errors}")
    print(f"{'='*50}")

    # Write detailed report
    report_path = os.path.expanduser("~/AI/state/results/migrate_memory_md_report.json")
    os.makedirs(os.path.dirname(report_path), exist_ok=True)
    with open(report_path, "w") as f:
        json.dump({
            "task": "migrate_memory_md",
            "files_processed": len(md_files),
            "inserted": inserted,
            "skipped_duplicate": skipped_dup,
            "skipped_empty": skipped_empty,
            "errors": errors,
            "details": report,
            "completed": datetime.datetime.now().isoformat()
        }, f, indent=2)
    print(f"\nDetailed report: {report_path}")


if __name__ == "__main__":
    main()
