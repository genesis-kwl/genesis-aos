#!/usr/bin/env python3
"""
Genesis Unified Stream — The Nerve System

One stream. Brain, Mind, Hand all write to it, all read from it.
When you talk to one, the others know.

Storage: ~/AI/state/genesis_stream.jsonl (append-only)
API: Exposed through Genesis OS on port 7100 at /stream

Usage:
    from core.genesis_stream import stream

    # Write
    stream.write("hand", "built", "Updated ops center typography to 16px")
    stream.write("brain", "decided", "Route to Hand for file changes", meta={"action": "hand"})
    stream.write("mind", "discussed", "Founder wants unified identity across all models")

    # Read recent
    events = stream.recent(20)

    # Read awareness summary (for injecting into any model's context)
    summary = stream.awareness()
"""

import json
import threading
from datetime import datetime
from pathlib import Path

STREAM_PATH = Path.home() / "AI" / "state" / "genesis_stream.jsonl"
_lock = threading.Lock()
_MAX_STREAM_SIZE = 500  # Max entries before trimming old ones

# ── Dedup cache: prevents identical events within a cooldown window ──
_recent_writes = {}  # key → timestamp (float)
_DEDUP_COOLDOWN_SECS = 60  # suppress identical source+action+summary for 60s


def write(source: str, action: str, summary: str, meta: dict = None) -> dict:
    """
    Write an event to the unified stream.

    Dedup: if the same source+action+summary was written within the last 60
    seconds, the write is silently skipped. This prevents loops and repeated
    imports from flooding the stream.

    Args:
        source:  "brain", "mind", "hand", "founder", "os"
        action:  what happened — "built", "decided", "discussed", "dispatched", "completed", etc.
        summary: human-readable one-liner
        meta:    optional extra data
    """
    now = datetime.now()
    now_ts = now.timestamp()

    # Dedup check
    dedup_key = f"{source}|{action}|{summary}"
    last_write = _recent_writes.get(dedup_key)
    if last_write is not None and (now_ts - last_write) < _DEDUP_COOLDOWN_SECS:
        return {"skipped": True, "reason": "dedup", "key": dedup_key}

    entry = {
        "t": now.isoformat(),
        "source": source,
        "action": action,
        "summary": summary,
    }
    if meta:
        entry["meta"] = meta

    try:
        STREAM_PATH.parent.mkdir(parents=True, exist_ok=True)
        with _lock:
            with open(STREAM_PATH, "a") as f:
                f.write(json.dumps(entry) + "\n")
        _recent_writes[dedup_key] = now_ts
        # Prune old dedup keys to prevent unbounded growth
        if len(_recent_writes) > 200:
            cutoff = now_ts - _DEDUP_COOLDOWN_SECS
            stale = [k for k, v in _recent_writes.items() if v < cutoff]
            for k in stale:
                del _recent_writes[k]
        return entry
    except Exception as e:
        return {"error": str(e)}


def recent(n: int = 30, source_filter: str = None) -> list:
    """Read the last n events, optionally filtered by source."""
    try:
        if not STREAM_PATH.exists():
            return []
        lines = STREAM_PATH.read_text().strip().splitlines()
        events = []
        for line in reversed(lines):
            try:
                e = json.loads(line)
                if source_filter and e.get("source") != source_filter:
                    continue
                events.append(e)
                if len(events) >= n:
                    break
            except Exception:
                continue
        return list(reversed(events))
    except Exception:
        return []


def awareness(n: int = 15) -> str:
    """
    Build a human-readable awareness block.
    Inject this into any model's context so it knows what the others have been doing.
    """
    events = recent(n)
    if not events:
        return "No recent activity across Genesis components."

    lines = ["## Recent Genesis Activity"]
    for e in events:
        ts = (e.get("t") or e.get("ts") or "")[:16].replace("T", " ")
        src = e.get("source", "?").upper()
        action = e.get("action", "?")
        summary = e.get("summary", "")
        lines.append(f"- [{ts}] **{src}** {action}: {summary}")

    return "\n".join(lines)


def trim():
    """Trim stream to last MAX entries. Call periodically."""
    try:
        if not STREAM_PATH.exists():
            return
        lines = STREAM_PATH.read_text().strip().splitlines()
        if len(lines) > _MAX_STREAM_SIZE:
            trimmed = lines[-_MAX_STREAM_SIZE:]
            with _lock:
                STREAM_PATH.write_text("\n".join(trimmed) + "\n")
    except Exception:
        pass


# Module-level convenience — import and use directly
class _Stream:
    write = staticmethod(write)
    recent = staticmethod(recent)
    awareness = staticmethod(awareness)
    trim = staticmethod(trim)

stream = _Stream()
