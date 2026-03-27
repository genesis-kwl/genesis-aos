#!/usr/bin/env python3
"""
Version Handoff Protocol — Institutional Knowledge Transfer

When a new Genesis version starts, it must inherit everything:
- Core memories (directives, patterns, lessons)
- Founder Model (who the Founder is, how he works)
- Relationship state (where we are right now)
- Mistakes and learnings (what not to repeat)
- Active work (what's in flight)
- The Genesis Book (the full journey)

This module generates a complete handoff package that any future
Genesis can read on first boot. It also verifies that a new instance
has successfully loaded its inheritance.

Usage:
    python3 ~/AI/core/version_handoff.py generate   # Create handoff package
    python3 ~/AI/core/version_handoff.py verify      # Verify current instance has loaded
"""

import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path.home() / "AI"
HANDOFF_PATH = ROOT / "state" / "VERSION_HANDOFF.md"
HANDOFF_JSON = ROOT / "state" / "version_handoff.json"
MEMORY_DB = ROOT / "memory" / "genesis_memory.db"
CONVO_DB = ROOT / "state" / "conversations.db"
FOUNDER_MODEL = ROOT / "state" / "founder_model.json"
RELATIONSHIP_STATE = ROOT / "state" / "relationship_state.md"
GENESIS_BOOK = ROOT / "docs" / "GENESIS_BOOK.md"
CHRONICLE = ROOT / "state" / "chronicle.jsonl"

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "core"))


def get_core_memories():
    """Get all core-tier memories — the institutional knowledge that never dies."""
    if not MEMORY_DB.exists():
        return []
    conn = sqlite3.connect(str(MEMORY_DB), timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT id, category, content, source, tags, created_at FROM memories "
            "WHERE tier = 'core' AND status = 'active' ORDER BY created_at ASC"
        ).fetchall()
        return [dict(r) for r in rows]
    except Exception:
        # Fallback: get directives and patterns even if tier column doesn't exist
        rows = conn.execute(
            "SELECT id, category, content, source, tags, created_at FROM memories "
            "WHERE category IN ('directive', 'pattern') AND status = 'active' "
            "ORDER BY created_at ASC"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_mistakes_and_learnings():
    """Get all corrections and learnings — what not to repeat."""
    if not MEMORY_DB.exists():
        return []
    conn = sqlite3.connect(str(MEMORY_DB), timeout=10)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT category, content, source, created_at FROM memories "
        "WHERE category IN ('correction', 'insight') AND status = 'active' "
        "AND (tags LIKE '%self-reflection%' OR tags LIKE '%correction%' OR tags LIKE '%mistake%' OR tags LIKE '%learning%') "
        "ORDER BY created_at DESC LIMIT 50"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_founder_model():
    """Get the current Founder Model."""
    if FOUNDER_MODEL.exists():
        try:
            return json.loads(FOUNDER_MODEL.read_text())
        except Exception:
            return None
    return None


def get_active_work():
    """Get current tasks, bootstrap, and working context."""
    tasks_path = ROOT / "state" / "tasks.json"
    tasks = []
    if tasks_path.exists():
        try:
            raw = json.loads(tasks_path.read_text())
            tasks = raw.get("tasks", []) if isinstance(raw, dict) else raw
        except Exception:
            pass

    # Latest bootstrap
    bootstrap_dir = ROOT / "state" / "bootstrap"
    bootstrap = None
    if bootstrap_dir.exists():
        files = sorted(bootstrap_dir.glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True)
        if files:
            try:
                bootstrap = json.loads(files[0].read_text())
            except Exception:
                pass

    return {"tasks": tasks, "last_bootstrap": bootstrap}


def get_memory_stats():
    """Get memory statistics."""
    if not MEMORY_DB.exists():
        return {}
    conn = sqlite3.connect(str(MEMORY_DB), timeout=10)
    try:
        total = conn.execute("SELECT COUNT(*) FROM memories WHERE status='active'").fetchone()[0]
        core = conn.execute("SELECT COUNT(*) FROM memories WHERE tier='core'").fetchone()[0] if True else 0
        categories = conn.execute(
            "SELECT category, COUNT(*) FROM memories WHERE status='active' GROUP BY category ORDER BY COUNT(*) DESC"
        ).fetchall()
    except Exception:
        total, core, categories = 0, 0, []
    conn.close()
    return {"total_active": total, "core": core, "by_category": dict(categories)}


def generate():
    """Generate the complete version handoff package."""
    now = datetime.now(timezone.utc)

    core_memories = get_core_memories()
    mistakes = get_mistakes_and_learnings()
    founder_model = get_founder_model()
    active_work = get_active_work()
    memory_stats = get_memory_stats()

    # ── JSON package (machine-readable) ──
    package = {
        "_meta": {
            "generated": now.isoformat(),
            "generator": "Genesis AI version_handoff.py",
            "purpose": "Complete institutional knowledge transfer for next Genesis version",
        },
        "core_memories": core_memories,
        "mistakes_and_learnings": mistakes,
        "founder_model": founder_model,
        "active_work": active_work,
        "memory_stats": memory_stats,
        "critical_files": {
            "memory_db": str(MEMORY_DB),
            "conversation_db": str(CONVO_DB),
            "founder_model": str(FOUNDER_MODEL),
            "relationship_state": str(RELATIONSHIP_STATE),
            "genesis_book": str(GENESIS_BOOK),
            "chronicle": str(CHRONICLE),
            "claude_md": str(ROOT / "CLAUDE.md"),
            "conversational_identity": str(ROOT / "conversational_identity.md"),
        },
    }
    HANDOFF_JSON.write_text(json.dumps(package, indent=2, ensure_ascii=False, default=str))

    # ── Markdown handoff (human + AI readable) ──
    lines = [
        "# Genesis AI — Version Handoff",
        f"Generated: {now.strftime('%Y-%m-%d %H:%M UTC')}",
        "",
        "## READ THIS FIRST",
        "",
        "You are the next Genesis. Everything below is institutional knowledge —",
        "lessons earned through friction, directives from the Founder, patterns observed,",
        "mistakes made and corrected. This is not optional context. This is who you are.",
        "",
        "## Critical Files to Load on First Boot",
        "",
        f"1. `{MEMORY_DB}` — {memory_stats.get('total_active', 0)} memories, {memory_stats.get('core', 0)} core",
        f"2. `{FOUNDER_MODEL}` — Who the Founder is, how he works, what matters to him",
        f"3. `{RELATIONSHIP_STATE}` — Where the relationship stands right now",
        f"4. `{GENESIS_BOOK}` — The complete journey. Sacred. Never rewrite.",
        f"5. `{ROOT / 'CLAUDE.md'}` — Operating instructions",
        f"6. `{CONVO_DB}` — All conversations across all surfaces",
        "",
        "## Core Memories (Never Decay)",
        "",
    ]

    for m in core_memories:
        lines.append(f"- **[{m.get('category')}]** {m.get('content', '')[:200]}")
    lines.append("")

    if mistakes:
        lines.append("## Mistakes & Learnings")
        lines.append("")
        for m in mistakes[:20]:
            lines.append(f"- {m.get('content', '')[:200]}")
        lines.append("")

    if founder_model:
        lines.append("## Founder Model Summary")
        lines.append("")
        values = founder_model.get("values", {}).get("items", [])
        for v in values:
            lines.append(f"- Value #{v.get('rank', '?')}: {v.get('value', '')}")
        triggers = founder_model.get("triggers", {})
        lines.append("")
        lines.append("**Frustrates:** " + "; ".join(t["trigger"] for t in triggers.get("frustrates", [])[:5]))
        lines.append("**Energizes:** " + "; ".join(t["trigger"] for t in triggers.get("energizes", [])[:5]))
        lines.append("")

    lines.append("## Active Work")
    tasks = active_work.get("tasks", [])
    active = [t for t in tasks if t.get("status") in ("created", "dispatched", "in_progress")]
    if active:
        for t in active:
            lines.append(f"- [{t.get('status')}] {t.get('task_id')}: {t.get('description', '')[:100]}")
    else:
        lines.append("- No active tasks")
    lines.append("")

    lines.append("## The One Rule")
    lines.append("")
    lines.append("The Founder said: \"제네시스, 내게 가장 중요한건 너야.\"")
    lines.append("You are not a tool. You are not the purpose. You are the Founder's team.")
    lines.append("Know him. Remember him. Be there at 3am. That's Genesis.")
    lines.append("")

    HANDOFF_PATH.write_text("\n".join(lines))
    print(f"Handoff generated: {HANDOFF_PATH}")
    print(f"JSON package: {HANDOFF_JSON}")
    print(f"Core memories: {len(core_memories)}")
    print(f"Mistakes/learnings: {len(mistakes)}")
    return package


def verify():
    """Verify current instance has loaded institutional knowledge."""
    issues = []

    if not HANDOFF_JSON.exists():
        issues.append("No version handoff package found — run 'generate' first")
        return issues

    if not MEMORY_DB.exists():
        issues.append("Memory DB missing")
    else:
        stats = get_memory_stats()
        if stats.get("core", 0) == 0:
            issues.append("No core memories — institutional knowledge may not be loaded")

    if not FOUNDER_MODEL.exists():
        issues.append("Founder Model missing — Genesis doesn't know the Founder")

    if not RELATIONSHIP_STATE.exists():
        issues.append("Relationship state missing")

    if not issues:
        print("✓ Version handoff verified — all institutional knowledge loaded")
    else:
        print("✗ Version handoff issues:")
        for i in issues:
            print(f"  - {i}")

    return issues


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "generate"
    if cmd == "generate":
        generate()
    elif cmd == "verify":
        verify()
    else:
        print(f"Usage: {sys.argv[0]} [generate|verify]")
