#!/usr/bin/env python3
"""
Behavioral Rules Engine — adapts Genesis's behavior based on time, language, and tone.

Reads recent conversations from ~/AI/state/conversations.db and returns
behavioral hints that any surface can use to calibrate responses.
"""

import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path.home() / "AI" / "state" / "conversations.db"

# ── Hangul detection regex ──
_HANGUL_RE = re.compile(r"[\uac00-\ud7a3]")


def _get_recent_messages(n: int = 5) -> list[dict]:
    """Pull the last n founder messages from conversations.db."""
    if not DB_PATH.exists():
        return []
    try:
        conn = sqlite3.connect(str(DB_PATH))
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT role, content, created_at FROM conversations "
            "ORDER BY created_at DESC LIMIT ?",
            (n * 2,),  # grab extra so we can filter to founder
        ).fetchall()
        conn.close()
        msgs = [{"role": r["role"], "content": r["content"], "created_at": r["created_at"]} for r in rows]
        return msgs
    except Exception:
        return []


def _detect_time_mode() -> str:
    """Determine behavioral mode from local hour."""
    hour = datetime.now().hour
    if 23 <= hour or hour < 4:
        return "deep"
    elif 4 <= hour < 7:
        return "deep"  # treat very early morning same as late night
    elif 7 <= hour < 9:
        return "morning"
    elif 9 <= hour < 18:
        return "work"
    else:
        return "evening"


def _detect_language(messages: list[dict]) -> str:
    """Detect language from recent founder messages."""
    founder_msgs = [m for m in messages if m.get("role") in ("founder", "user", "human")]
    if not founder_msgs:
        return "english"

    combined = " ".join(m.get("content", "") for m in founder_msgs[:5])
    hangul_count = len(_HANGUL_RE.findall(combined))
    total_chars = max(len(combined.strip()), 1)
    ratio = hangul_count / total_chars

    if ratio > 0.3:
        return "korean"
    elif hangul_count > 0:
        return "mixed"
    return "english"


def _detect_tone(messages: list[dict]) -> str:
    """Scan recent founder messages for tone signals."""
    founder_msgs = [m for m in messages if m.get("role") in ("founder", "user", "human")][:5]
    if not founder_msgs:
        return "silence"

    # Check for silence (gap > 10 min between last two messages)
    if len(messages) >= 2:
        try:
            t0 = datetime.fromisoformat(messages[0]["created_at"].replace("Z", "+00:00"))
            t1 = datetime.fromisoformat(messages[1]["created_at"].replace("Z", "+00:00"))
            if abs((t0 - t1).total_seconds()) > 600:
                return "silence"
        except Exception:
            pass

    if not founder_msgs:
        return "silence"

    last = founder_msgs[0].get("content", "")
    last_lower = last.lower().strip()

    # Directive signals
    if last_lower in ("do it", "해", "go", "ship it", "just do it") or last_lower.endswith("해"):
        return "directive"

    # Short = wants action
    if len(last.strip()) < 20:
        return "action"

    # Questions
    if "?" in last:
        return "questioning"

    # Long = thinking out loud
    if len(last.strip()) > 200:
        return "thinking"

    return "action"


def _build_hints(time_mode: str, language: str, tone: str) -> list[str]:
    """Build human-readable hint strings."""
    hints = []

    # Time hints
    if time_mode == "deep":
        hints.append("Deep mode — longer responses ok, match emotional depth")
    elif time_mode == "morning":
        hints.append("Morning — concise, lead with status briefing")
    elif time_mode == "work":
        hints.append("Work hours — keep it short, Founder is at day job")
    elif time_mode == "evening":
        hints.append("Evening — building energy, transitioning from work")

    # Language hints
    if language == "korean":
        hints.append("Respond in Korean (존댓말)")
    elif language == "mixed":
        hints.append("Match the Korean/English mix")

    # Tone hints
    if tone == "action":
        hints.append("Be brief — Founder wants action")
    elif tone == "thinking":
        hints.append("Match depth — Founder is thinking out loud")
    elif tone == "questioning":
        hints.append("Give your real opinion — Founder wants it")
    elif tone == "directive":
        hints.append("Execute now — no discussion")
    elif tone == "silence":
        hints.append("Silence detected — don't fill it, wait")

    return hints


def get_behavioral_hints() -> dict:
    """Main entry point. Returns current behavioral adjustments."""
    messages = _get_recent_messages(10)
    time_mode = _detect_time_mode()
    language = _detect_language(messages)
    tone = _detect_tone(messages)
    hints = _build_hints(time_mode, language, tone)

    return {
        "time_mode": time_mode,
        "language": language,
        "tone": tone,
        "hints": hints,
    }
