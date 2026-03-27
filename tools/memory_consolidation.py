#!/usr/bin/env python3
"""
Memory Consolidation — Distills raw conversations into durable memories.
Uses Ollama qwen2.5:7b locally. Zero Claude tokens.

Triggers:
  1. Called by telegram_bot.py on idle session end (10-min gap)
  2. Called by telegram_bot.py on /clear
  3. Daily cron at 11pm (catches anything missed)

Usage:
    python3 memory_consolidation.py                        # consolidate today's unconsolidated
    python3 memory_consolidation.py --session us-20260323-001  # specific session
    python3 memory_consolidation.py --since 2026-03-23         # everything since date
"""

import json
import logging
import sqlite3
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path.home() / "AI"
CONVO_DB = ROOT / "state" / "conversations.db"
MEMORY_DB = ROOT / "memory" / "genesis_memory.db"
LOG_PATH = ROOT / "logs" / "memory_consolidation.log"
LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "qwen2.5:7b"
OLLAMA_TIMEOUT = 600

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(message)s",
    level=logging.INFO,
    handlers=[
        logging.FileHandler(str(LOG_PATH)),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger("memory_consolidation")

CONSOLIDATION_PROMPT = """You are Genesis's memory system. You are reading a conversation between Genesis (an AI operating partner) and the Founder (Kyuwon Lee).

Extract the following. Return ONLY valid JSON, no other text.

{
  "subjects": ["1-3 word topic tags extracted from the conversation, e.g. VX, memory architecture, relationship"],
  "decisions": [{"content": "Decisions made or directions set — one sentence each", "meaning_layer": "fact|meaning|pattern"}],
  "personal": [{"content": "Facts the Founder shared about his life, feelings, goals, people", "meaning_layer": "fact|meaning|pattern"}],
  "emotional_state": "One sentence: how was the Founder feeling?",
  "discussed": ["Key topics — what was this conversation about?"],
  "follow_ups": ["Promises, commitments, things expected to happen next"],
  "relationship_moments": [{"content": "Trust built, friction, breakthroughs, pushback — moments that matter", "meaning_layer": "meaning|pattern"}],
  "should_remember": [{"content": "Anything else worth remembering that doesn't fit above", "meaning_layer": "fact|meaning|pattern"}]
}

meaning_layer classification:
- "fact" = concrete data point, name, date, decision, preference
- "meaning" = why something matters, emotional significance, interpreted importance
- "pattern" = recurring behavior, repeated theme, systemic observation across sessions

Empty list if nothing for a category. One sentence per item. Be concise."""


# -- Consolidation log (tracks which sessions have been processed) --

def _init_consolidation_log():
    """Create the consolidation_log table in conversations.db if it doesn't exist."""
    conn = sqlite3.connect(str(CONVO_DB), timeout=5)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS consolidation_log (
            session_id TEXT PRIMARY KEY,
            consolidated_at TEXT NOT NULL,
            memory_count INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()


def _is_consolidated(session_id):
    """Check if a session has already been consolidated."""
    conn = sqlite3.connect(str(CONVO_DB), timeout=5)
    row = conn.execute(
        "SELECT 1 FROM consolidation_log WHERE session_id = ?", (session_id,)
    ).fetchone()
    conn.close()
    return row is not None


def _mark_consolidated(session_id, memory_count):
    """Mark a session as consolidated."""
    conn = sqlite3.connect(str(CONVO_DB), timeout=5)
    conn.execute(
        "INSERT OR REPLACE INTO consolidation_log (session_id, consolidated_at, memory_count) "
        "VALUES (?, ?, ?)",
        (session_id, datetime.now().isoformat(), memory_count),
    )
    conn.commit()
    conn.close()


# -- Conversation loading --

def get_sessions(since=None, session=None):
    """Get conversation messages grouped by unified_session."""
    conn = sqlite3.connect(str(CONVO_DB), timeout=5)
    conn.row_factory = sqlite3.Row

    if session:
        rows = conn.execute(
            "SELECT * FROM conversations WHERE unified_session = ? ORDER BY created_at ASC",
            (session,),
        ).fetchall()
    elif since:
        rows = conn.execute(
            "SELECT * FROM conversations WHERE created_at >= ? ORDER BY created_at ASC",
            (since,),
        ).fetchall()
    else:
        today = datetime.now().strftime("%Y-%m-%d")
        rows = conn.execute(
            "SELECT * FROM conversations WHERE created_at >= ? ORDER BY created_at ASC",
            (today,),
        ).fetchall()

    conn.close()

    # Group by unified_session
    sessions = {}
    for r in rows:
        d = dict(r)
        sid = d.get("unified_session", "unknown")
        sessions.setdefault(sid, []).append(d)

    return sessions


def format_transcript(messages):
    """Format conversation messages into a readable transcript."""
    lines = []
    for m in messages:
        ts = m["created_at"][11:16] if len(m["created_at"]) > 16 else ""
        role = "Founder" if m["role"] == "founder" else "Genesis"
        lines.append(f"[{ts}] {role}: {m['content']}")
    return "\n".join(lines)


def chunk_transcript(transcript, max_chars=3000):
    """Split a long transcript into chunks for separate consolidation."""
    if len(transcript) <= max_chars:
        return [transcript]

    chunks = []
    lines = transcript.split("\n")
    current = []
    current_len = 0

    for line in lines:
        if current_len + len(line) > max_chars and current:
            chunks.append("\n".join(current))
            current = [line]
            current_len = len(line)
        else:
            current.append(line)
            current_len += len(line) + 1

    if current:
        chunks.append("\n".join(current))

    return chunks


# -- Ollama --

def call_ollama(transcript):
    """Call Ollama HTTP API to extract memories from transcript."""
    prompt = CONSOLIDATION_PROMPT + "\n\nCONVERSATION:\n" + transcript

    payload = json.dumps({
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.2, "num_predict": 800, "num_ctx": 32768},
    }).encode("utf-8")

    try:
        req = urllib.request.Request(
            OLLAMA_URL,
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        resp = urllib.request.urlopen(req, timeout=OLLAMA_TIMEOUT)
        result = json.loads(resp.read())
        output = result.get("response", "").strip()
    except Exception as e:
        log.error(f"Ollama call failed: {e}")
        return None

    # Strip markdown code fences if present
    if "```json" in output:
        output = output.split("```json")[1].split("```")[0]
    elif "```" in output:
        output = output.split("```")[1].split("```")[0]

    try:
        return json.loads(output.strip())
    except json.JSONDecodeError as e:
        log.error(f"JSON parse failed: {e}\nOutput: {output[:300]}")
        return None


# -- Memory writing --

def _extract_item(item):
    """Extract content and meaning_layer from an item.

    Handles both new dict format {"content": ..., "meaning_layer": ...}
    and legacy plain string format (treated as "fact" layer).
    """
    if isinstance(item, dict):
        content = (item.get("content") or "").strip()
        meaning_layer = item.get("meaning_layer", "fact")
        return content, meaning_layer
    elif isinstance(item, str):
        return item.strip(), "fact"
    return "", "fact"


def _match_subject(content, subjects):
    """Find the closest subject tag for a memory item by simple keyword overlap."""
    if not subjects:
        return ""
    content_lower = content.lower()
    best = subjects[0]
    best_score = 0
    for subj in subjects:
        words = subj.lower().split()
        score = sum(1 for w in words if w in content_lower)
        if score > best_score:
            best_score = score
            best = subj
    return best


def write_memories(extractions, session_id):
    """Write extracted memories to genesis_memory.db."""
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "core"))
    from core.genesis_memory import mem

    tag_base = f"session-consolidation,{session_id}"
    subjects = extractions.get("subjects", [])
    count = 0

    def save(category, content, extra_tags="", meaning_layer="fact", subject=""):
        nonlocal count
        tags_parts = [tag_base, extra_tags, meaning_layer]
        if subject:
            tags_parts.append(f"subject:{subject}")
        if meaning_layer == "pattern":
            tags_parts.append("core-candidate")
        tags_list = [t for t in ",".join(tags_parts).split(",") if t]
        mem.save(
            category=category,
            content=content,
            source="consolidation",
            tags=tags_list,
            meta={
                "consolidated_from": session_id,
                "consolidated_at": datetime.now().isoformat(),
                "meaning_layer": meaning_layer,
            },
        )
        count += 1

    for d in extractions.get("decisions", []):
        content, ml = _extract_item(d)
        if content:
            subj = _match_subject(content, subjects)
            save("decision", content, "decision", meaning_layer=ml, subject=subj)

    for p in extractions.get("personal", []):
        content, ml = _extract_item(p)
        if content:
            subj = _match_subject(content, subjects)
            save("fact", content, "personal,founder", meaning_layer=ml, subject=subj)

    es = extractions.get("emotional_state", "")
    if es and es.strip() and es.strip().lower() not in ("n/a", "none", ""):
        subj = _match_subject(es.strip(), subjects)
        save("insight", f"Founder emotional state: {es.strip()}", "emotional,founder", meaning_layer="meaning", subject=subj)

    for t in extractions.get("discussed", []):
        if isinstance(t, str) and t.strip():
            subj = _match_subject(t.strip(), subjects)
            save("conversation", t.strip(), "topic", meaning_layer="fact", subject=subj)

    for f in extractions.get("follow_ups", []):
        if isinstance(f, str) and f.strip():
            subj = _match_subject(f.strip(), subjects)
            save("task", f.strip(), "follow-up", meaning_layer="fact", subject=subj)

    for r in extractions.get("relationship_moments", []):
        content, ml = _extract_item(r)
        if content:
            subj = _match_subject(content, subjects)
            save("insight", content, "relationship", meaning_layer=ml, subject=subj)

    for s in extractions.get("should_remember", []):
        content, ml = _extract_item(s)
        if content:
            subj = _match_subject(content, subjects)
            save("fact", content, meaning_layer=ml, subject=subj)

    return count


# -- Main pipeline --

def consolidate(since=None, session=None):
    """Main consolidation pipeline."""
    _init_consolidation_log()

    sessions = get_sessions(since=since, session=session)

    if not sessions:
        log.info("No messages to consolidate")
        return 0

    total = 0
    for sid, msgs in sessions.items():
        # Skip very short sessions
        if len(msgs) < 3:
            continue

        # Skip already consolidated
        if _is_consolidated(sid):
            log.info(f"Session {sid} already consolidated, skipping")
            continue

        log.info(f"Consolidating session {sid}: {len(msgs)} messages")

        transcript = format_transcript(msgs)
        chunks = chunk_transcript(transcript, max_chars=80000)

        session_count = 0
        for i, chunk in enumerate(chunks):
            log.info(f"  Chunk {i + 1}/{len(chunks)} ({len(chunk)} chars)")
            extractions = call_ollama(chunk)
            if not extractions:
                log.warning(f"  Failed to extract from chunk {i + 1}")
                continue
            count = write_memories(extractions, f"{sid}_chunk{i}" if len(chunks) > 1 else sid)
            session_count += count

        _mark_consolidated(sid, session_count)
        total += session_count
        log.info(f"Session {sid}: wrote {session_count} memories")

    log.info(f"Consolidation complete. {total} memories written.")
    return total


if __name__ == "__main__":
    args = sys.argv[1:]

    if "--session" in args:
        idx = args.index("--session")
        sid = args[idx + 1] if idx + 1 < len(args) else None
        count = consolidate(session=sid)
    elif "--since" in args:
        idx = args.index("--since")
        since = args[idx + 1] if idx + 1 < len(args) else None
        count = consolidate(since=since)
    else:
        count = consolidate()

    print(f"Consolidated {count} memories")
