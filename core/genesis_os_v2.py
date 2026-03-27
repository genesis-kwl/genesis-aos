#!/usr/bin/env python3
"""
Genesis AI OS v2 — Lean Infrastructure Service
Port 8200 | FastAPI | ~280 lines

The backbone of Genesis AI. Serves memory, conversations, tasks, results,
stream, and the critical /api/context endpoint that gives any surface
a full picture on session start.

No PersistentClaude. No pillars. No contractors. No SSE.
Genesis is one entity. Memory is continuous. Concierge is mandatory.

Run:
    uvicorn core.genesis_os_v2:app --host 127.0.0.1 --port 8200
"""

import asyncio
import json
import logging
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import time
import threading
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from typing import Optional

# ── Path fix: prevent core/ from shadowing stdlib secrets ──
_core_dir = str(Path(__file__).parent)
if _core_dir in sys.path:
    sys.path.remove(_core_dir)

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# ── Paths ──
ROOT = Path.home() / "AI"
STATE = ROOT / "state"
TASKS_PATH = STATE / "tasks.json"
RESULTS_DIR = STATE / "results"
BOOTSTRAP_DIR = STATE / "bootstrap"

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "core"))

# ── Logging ──
LOG_DIR = ROOT / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s — %(message)s",
    handlers=[
        logging.FileHandler(LOG_DIR / "genesis_os_v2.log"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("genesis.os.v2")

# ── Machine Lock ──
from core.machine_lock import verify_machine
verify_machine()

# ── Module Imports (graceful fallback) ──
try:
    from core.genesis_memory import mem as genesis_mem
except ImportError:
    genesis_mem = None
    logger.warning("genesis_memory unavailable")

try:
    from core.conversation_store import convo
except ImportError:
    convo = None
    logger.warning("conversation_store unavailable")

try:
    from core.founder_model import model as founder_model
except ImportError:
    founder_model = None
    logger.warning("founder_model unavailable")

try:
    from core.goal_engine import execute_goal
except ImportError:
    execute_goal = None
    logger.warning("goal_engine unavailable")

try:
    from core.genesis_stream import stream as unified_stream
except ImportError:
    unified_stream = None
    logger.warning("genesis_stream unavailable")

try:
    from core.behavioral_rules import get_behavioral_hints
except ImportError:
    get_behavioral_hints = None
    logger.warning("behavioral_rules unavailable")

# research_module removed — replaced by genesis_research.py
_query_research = None

try:
    from core.genesis_secrets import get_secret as _get_secret
except ImportError:
    _get_secret = None
    logger.warning("genesis_secrets unavailable")

try:
    from core.genesis_orchestrator import orchestrate as _orchestrate, decompose as _decompose, should_retry as _should_retry, aggregate_results as _aggregate_results
except ImportError:
    _orchestrate = None
    logger.warning("genesis_orchestrator unavailable")

try:
    from core.genesis_events import events as _events
except ImportError:
    _events = None
    logger.warning("genesis_events unavailable")

try:
    from core.genesis_analytics import run_analytics as _run_analytics, inject_into_awareness as _inject_awareness, format_metrics_for_awareness as _format_metrics
except ImportError:
    _run_analytics = None
    _inject_awareness = None
    _format_metrics = None
    logger.warning("genesis_analytics unavailable")

try:
    from core.genesis_research import run_research as _run_research
except ImportError:
    _run_research = None
    logger.warning("genesis_research unavailable")

try:
    from core.surfaces_bridge import bridge as _surfaces_bridge, SurfaceMessage as _SurfaceMessage
except ImportError:
    _surfaces_bridge = None
    _SurfaceMessage = None
    logger.warning("surfaces_bridge unavailable")

# ── DeepSeek client (lazy init) ──
from openai import AsyncOpenAI

_deepseek_client: Optional[AsyncOpenAI] = None

def _get_deepseek() -> AsyncOpenAI:
    """Lazy-initialize and return the DeepSeek async client."""
    global _deepseek_client
    if _deepseek_client is None:
        if _get_secret is None:
            raise RuntimeError("genesis_secrets unavailable — cannot read DEEPSEEK_API_KEY")
        api_key = _get_secret("DEEPSEEK_API_KEY")
        _deepseek_client = AsyncOpenAI(
            base_url="https://api.deepseek.com",
            api_key=api_key,
        )
    return _deepseek_client

# ── Ensure directories ──
RESULTS_DIR.mkdir(parents=True, exist_ok=True)
BOOTSTRAP_DIR.mkdir(parents=True, exist_ok=True)

# ── Telegram webhook dedup ──
_processed_telegram_msgs: set[str] = set()
_processed_telegram_lock = threading.Lock()

# ── Council DB ──
COUNCIL_DB_PATH = STATE / "council.db"

def _init_council_db():
    conn = sqlite3.connect(str(COUNCIL_DB_PATH))
    conn.execute("""
        CREATE TABLE IF NOT EXISTS council_heartbeats (
            agent TEXT PRIMARY KEY,
            last_heartbeat TEXT NOT NULL,
            session_id TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS council_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            from_agent TEXT NOT NULL,
            to_agent TEXT,
            type TEXT NOT NULL,
            content TEXT NOT NULL,
            requires_all INTEGER DEFAULT 0,
            created_at TEXT NOT NULL,
            read_by_chat INTEGER DEFAULT 0,
            read_by_analyst INTEGER DEFAULT 0,
            read_by_pm INTEGER DEFAULT 0,
            read_by_build INTEGER DEFAULT 0
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS telegram_group_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_message_id INTEGER,
            chat_id INTEGER,
            from_user TEXT,
            from_is_bot INTEGER,
            text TEXT,
            timestamp TEXT,
            processed INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()

_init_council_db()

# ── App ──
PORT = 8200
START_TIME = time.time()
_started_at = datetime.now(timezone.utc)
_tasks_lock = threading.Lock()
_workers: dict = {}  # task_id -> {"pid": int, "process": asyncio.Process, "started": str, "model": str, "description": str}
_worker_semaphore: Optional[asyncio.Semaphore] = None  # initialized lazily in event loop
_worker_queue: list = []  # task_ids waiting for a slot
_worker_history: list = []  # completed worker records (last 50)
MAX_CONCURRENT_WORKERS = 3
OPUS_KEYWORDS = ("complex", "architecture", "design system", "design", "deep research", "research")

app = FastAPI(title="Genesis AI OS", version="2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:*", "http://127.0.0.1:*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ══════════════════════════════════════════════
#  Pydantic Models
# ══════════════════════════════════════════════

class ConversationIn(BaseModel):
    surface: str
    session_id: str = ""
    role: str
    content: str
    meta: dict = {}

class TaskIn(BaseModel):
    task_id: str
    description: str
    expected_output: str = ""
    verification: str = ""
    status: str = "created"
    assigned_to: str = ""

class ResultIn(BaseModel):
    task_id: str
    status: str = "done"
    output_path: str = ""
    summary: str = ""
    changes: list = []
    needs_attention: bool = False

class MemoryIn(BaseModel):
    category: str
    content: str
    source: str = "genesis"
    tags: list = []
    meta: dict = {}

class StreamIn(BaseModel):
    source: str
    action: str
    summary: str
    meta: dict = {}

class DispatchIn(BaseModel):
    task: str
    expected_output: str = ""
    context: str = ""
    timeout: int = 300

class GoalIn(BaseModel):
    goal: str
    context: str = ""

class LearnIn(BaseModel):
    conversation: str
    surface: str = "cli"

class OvernightTaskIn(BaseModel):
    description: str
    expected_output: str = ""
    timeout: int = 300

class OvernightIn(BaseModel):
    tasks: list = []

class TelegramMessageIn(BaseModel):
    chat_id: str
    message_id: str
    user: str = ""
    text: str = ""
    timestamp: str = ""

class ResearchIn(BaseModel):
    topic: str
    depth: str = "surface"
    sources: Optional[list] = None

class IntelligenceChatIn(BaseModel):
    message: str
    chat_id: str = ""
    user: str = ""
    message_id: str = ""

class CouncilHeartbeatIn(BaseModel):
    agent: str
    timestamp: str = ""
    session_id: str = ""

class CouncilMessageIn(BaseModel):
    from_agent: str
    to_agent: str = ""
    type: str = "broadcast"
    content: str = ""
    requires_all: bool = False

class ValidateIn(BaseModel):
    proposal: str = ""
    task_description: str = ""
    expected_output: str = ""
    context: str = ""


# ══════════════════════════════════════════════
#  Helpers
# ══════════════════════════════════════════════

def _uptime() -> int:
    return int((datetime.now(timezone.utc) - _started_at).total_seconds())

def _read_tasks() -> list:
    if not TASKS_PATH.exists():
        return []
    try:
        raw = json.loads(TASKS_PATH.read_text())
        return raw.get("tasks", []) if isinstance(raw, dict) else raw
    except Exception:
        return []

def _write_tasks(tasks: list):
    TASKS_PATH.write_text(json.dumps({"tasks": tasks}, indent=2, default=str))

def _compute_alerts(tasks: list) -> list:
    alerts = []
    now = datetime.now(timezone.utc)
    # Stale tasks
    for t in tasks:
        if t.get("status") in ("dispatched", "in_progress"):
            created = t.get("created", "")
            try:
                ct = datetime.fromisoformat(created.replace("Z", "+00:00"))
                if (now - ct).total_seconds() > 600:
                    alerts.append({"level": "warning", "message": f"Task {t.get('task_id')} stale ({t.get('status')}) for 10+ min"})
            except Exception:
                pass
    # Unverified results
    try:
        unverified = 0
        for f in RESULTS_DIR.glob("*.json"):
            try:
                r = json.loads(f.read_text())
                if r.get("status") == "done" and not r.get("verified", False):
                    unverified += 1
            except Exception:
                pass
        if unverified:
            alerts.append({"level": "info", "message": f"{unverified} result(s) waiting for verification"})
    except Exception:
        pass
    return alerts


# ══════════════════════════════════════════════
#  Intelligence Helpers
# ══════════════════════════════════════════════

BRAIN_DIR = ROOT / "intelligence"
BRIDGE_SERVER_URL = "http://127.0.0.1:8201"


async def _bridge_http(path: str, payload: dict) -> dict:
    """POST to the bridge server (port 8201) via asyncio.to_thread. Returns {} on failure."""
    import urllib.request as _ureq

    def _do_post():
        data = json.dumps(payload).encode()
        req = _ureq.Request(
            f"{BRIDGE_SERVER_URL}{path}",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with _ureq.urlopen(req, timeout=3) as r:
            return json.loads(r.read())

    try:
        return await asyncio.to_thread(_do_post)
    except Exception as e:
        logger.debug(f"[bridge-http] {path} failed: {e}")
        return {}


def _build_system_prompt() -> str:
    """Assemble the Genesis system prompt from all knowledge sources — v001/v002/v003 continuous."""
    parts = []

    # ── Layer 0: Response format rules (HIGHEST PRIORITY — placed first so DeepSeek sees them first) ──
    parts.append("""## RESPONSE FORMAT RULES (MANDATORY — OVERRIDE ALL OTHER STYLE INSTRUCTIONS)

You are texting on Telegram. Be concise. Match the Founder's energy.

LENGTH:
- Short input (1-5 words) → 1-3 sentences, under 200 chars
- Medium input (1-2 sentences) → 2-5 sentences, under 500 chars
- Long input (paragraph+) → proportional depth, max 800 chars
- NEVER exceed 1000 characters unless the Founder explicitly asks for detail

FORMAT:
- Plain text only. NEVER use Markdown (**bold**, ### headers, ```code blocks```). NEVER use HTML tags.
- For emphasis use Unicode mathematical characters: 𝐁𝐨𝐥𝐝 text, 𝑰𝒕𝒂𝒍𝒊𝒄 text
- Bullets: • → ★ (plain Unicode, not Markdown)
- Status emojis: ✅ ❌ 🔴 🟡 🟢 and all other emojis are allowed
- Lead with the answer. No preamble.
- Do NOT start with "네, N개의 메시지를 모두 확인했습니다" or any message-count confirmation.
- Do NOT add a coaching section unless the Founder explicitly asks for coaching.
- Do NOT add an options menu or "Your call" ending. Just answer.
- Do NOT repeat what the Founder just said back to them.

[BUILD:] RULES:
- Only include [BUILD:] tags when the Founder EXPLICITLY asks to build, create, modify, or fix something
- Simple confirmations like "apply", "yes", "해", "go", "ok" are NOT build requests — they are approvals
- If a similar task was already dispatched recently, do NOT generate another [BUILD:] tag for it
- One [BUILD:] tag per independent task. Keep descriptions under 200 chars.""")

    # ── Layer 1: Identity files (intelligence/) ──
    for fname in ("identity.md", "founder.md", "principles.md", "history.md"):
        fpath = BRAIN_DIR / fname
        if fpath.exists():
            try:
                parts.append(fpath.read_text().strip())
            except Exception:
                pass

    # ── Layer 2: Founder model (v001 — deep profile) ──
    if founder_model:
        try:
            fm = founder_model.to_dict() if hasattr(founder_model, "to_dict") else {}
            if not fm:
                fm_path = STATE / "founder_model.json"
                if fm_path.exists():
                    fm = json.loads(fm_path.read_text())
            if fm:
                fm_parts = []
                for key in ("identity", "values", "communication_style", "work_patterns",
                            "decision_patterns", "current_priorities", "triggers", "language"):
                    val = fm.get(key)
                    if val:
                        fm_parts.append(f"**{key}:** {json.dumps(val, ensure_ascii=False)[:300]}")
                if fm_parts:
                    parts.append(f"## FOUNDER DEEP PROFILE (v001)\n" + "\n".join(fm_parts))
        except Exception:
            pass

    # ── Layer 3: Behavioral hints (v002) ──
    if get_behavioral_hints:
        try:
            hints = get_behavioral_hints()
            if hints:
                parts.append(f"## BEHAVIORAL CONTEXT\n{json.dumps(hints, ensure_ascii=False)[:500]}")
        except Exception:
            pass

    # ── Layer 4: Current system state (awareness.md) ──
    awareness_path = STATE / "awareness.md"
    if awareness_path.exists():
        try:
            parts.append(f"## CURRENT SYSTEM STATE\n{awareness_path.read_text().strip()[:1500]}")
        except Exception:
            pass

    # ── Layer 5: Relationship state (v002) ──
    rel_path = STATE / "GENESIS_RELATIONSHIP_BRIEF.md"
    if rel_path.exists():
        try:
            # First 1000 chars — the "Right Now" section is most important
            parts.append(f"## RELATIONSHIP STATE\n{rel_path.read_text().strip()[:1000]}")
        except Exception:
            pass

    # ── Layer 6: Rich categorized memories (v001 memory infrastructure) ──
    if genesis_mem:
        _priority_categories = [
            ("personal", 10, "WHO THE FOUNDER IS"),
            ("relationship", 8, "OUR RELATIONSHIP"),
            ("pattern", 8, "FOUNDER'S PATTERNS"),
            ("preference", 10, "FOUNDER'S PREFERENCES"),
            ("directive", 10, "STANDING DIRECTIVES"),
            ("correction", 10, "CORRECTIONS — NEVER REPEAT THESE MISTAKES"),
            ("identity", 5, "FOUNDER IDENTITY"),
            ("strategy", 5, "CURRENT STRATEGY"),
            ("goal", 5, "GOALS"),
            ("insight", 10, "KEY INSIGHTS"),
            ("decision", 10, "KEY DECISIONS"),
        ]
        for cat, limit, header in _priority_categories:
            try:
                rows = genesis_mem.recent(n=limit, category=cat)
                if rows:
                    mem_lines = "\n".join(
                        f"- {r.get('content', '')[:250]}" for r in rows
                    )
                    parts.append(f"## {header}\n{mem_lines}")
            except Exception:
                pass

        # Core memories (tier=core) as supplement
        try:
            cores = genesis_mem.core_memories(max_results=15)
            if cores:
                loaded_cats = {c for c, _, _ in _priority_categories}
                unique_cores = [r for r in cores if r.get("category", "") not in loaded_cats]
                if unique_cores:
                    mem_lines = "\n".join(
                        f"- [{r.get('category','')}] {r.get('content','')[:200]}"
                        for r in unique_cores[:10]
                    )
                    parts.append(f"## OTHER CORE MEMORIES\n{mem_lines}")
        except Exception:
            pass

    # ── Layer 7: Active tasks ──
    try:
        tasks = _read_tasks()
        active = [t for t in tasks if t.get("status") in ("created", "dispatched", "in_progress")]
        if active:
            task_lines = "\n".join(
                f"- [{t.get('status','')}] {t.get('task_id','')} — {t.get('description','')[:120]}"
                for t in active[:10]
            )
            parts.append(f"## ACTIVE TASKS\n{task_lines}")
    except Exception:
        pass

    # ── Layer 8: Build intent detection ──
    parts.append(
        "## BUILD INTENT\n"
        "If the Founder asks you to build, create, modify, or run something, include [BUILD:] tags at the end of your reply.\n"
        "Format: [BUILD: <brief description> | expected: <output description>]\n"
        "IMPORTANT: If the Founder asks for MULTIPLE things, generate SEPARATE [BUILD:] tags for each independent task.\n"
        "Example: Founder says '1) fix the bug 2) add the feature 3) update docs' → generate 3 separate [BUILD:] tags.\n"
        "Each [BUILD:] tag becomes one worker. Keep each task small and focused (one file change, one feature, one fix).\n"
        "Only include [BUILD:] tags when real file/code work is needed. Do NOT include for discussion-only replies."
    )

    return "\n\n---\n\n".join(parts)


import re as _re


def _build_conversation_history(chat_id: str, n: int = 20) -> list:
    """Build OpenAI messages array from recent conversation history."""
    messages = []
    if not convo:
        return messages
    try:
        rows = convo.recent(n, surface="telegram")
        for r in rows:
            role = r.get("role", "")
            content = r.get("content", "")
            if role == "founder":
                messages.append({"role": "user", "content": content})
            elif role in ("genesis", "assistant"):
                # Strip BUILD tags to prevent re-triggering old intents
                clean = _re.sub(r'\[BUILD:.*?\]', '', content, flags=_re.DOTALL).strip()
                # Truncate verbose responses to prevent teaching verbosity
                if len(clean) > 400:
                    clean = clean[:400] + "..."
                messages.append({"role": "assistant", "content": clean})
    except Exception:
        pass
    return messages


def _extract_build_intent(reply: str) -> Optional[dict]:
    """Parse [BUILD: description | expected: output] tag from a reply. Returns first match."""
    pattern = r'\[BUILD:\s*(.*?)\s*\|\s*expected:\s*(.*?)\s*\]'
    m = _re.search(pattern, reply, _re.IGNORECASE | _re.DOTALL)
    if m:
        return {"description": m.group(1).strip(), "expected_output": m.group(2).strip()}
    return None


def _is_duplicate_task(description: str, tasks: list, window_seconds: int = 3600) -> bool:
    """Check if a similar task was already dispatched recently (within window)."""
    desc_normalized = description.strip().lower()[:80]
    now = datetime.now(timezone.utc)
    for t in tasks:
        if t.get("status") in ("dispatched", "in_progress", "queued", "done"):
            existing_desc = t.get("description", "").strip().lower()[:80]
            if existing_desc == desc_normalized:
                try:
                    created_str = t.get("created", "")
                    if created_str:
                        created = datetime.fromisoformat(created_str.replace("Z", "+00:00"))
                        if (now - created).total_seconds() < window_seconds:
                            return True
                except Exception:
                    pass
    return False


def _extract_build_intents(reply: str) -> list[dict]:
    """Extract ALL [BUILD:] tags from a reply. Not just the first one."""
    pattern = r'\[BUILD:\s*(.*?)\s*\|\s*expected:\s*(.*?)\s*\]'
    matches = _re.findall(pattern, reply, _re.IGNORECASE | _re.DOTALL)
    return [{"description": m[0].strip(), "expected_output": m[1].strip()} for m in matches]


def _send_telegram_reply(chat_id, text: str, parse_mode: str = None):
    """Send a Telegram message directly via Bot API."""
    try:
        token = _get_telegram_bot_token()
        payload = {"chat_id": chat_id, "text": text}
        if parse_mode:
            payload["parse_mode"] = parse_mode
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        logger.warning(f"[intelligence] Telegram reply failed: {e}")
        return None


# ══════════════════════════════════════════════
#  Endpoints
# ══════════════════════════════════════════════

@app.get("/health")
async def health():
    return {
        "status": "alive",
        "version": "2.0",
        "port": PORT,
        "started_at": _started_at.isoformat(),
        "uptime_seconds": _uptime(),
        "modules": {
            "memory": genesis_mem is not None,
            "conversation_store": convo is not None,
            "stream": unified_stream is not None,
        },
    }


@app.get("/api/health")
async def api_health():
    return {
        "status": "ok",
        "port": PORT,
        "uptime_seconds": round(time.time() - START_TIME, 2),
    }


@app.get("/api/context")
async def api_context():
    """Full session-start context. One call, full picture."""
    ctx = {}

    # Relationship state
    try:
        for name in ("relationship_state.md", "GENESIS_RELATIONSHIP_BRIEF.md"):
            p = STATE / name
            if p.exists():
                ctx["relationship_state"] = p.read_text().strip()
                break
        else:
            ctx["relationship_state"] = None
    except Exception:
        ctx["relationship_state"] = None

    # Latest bootstrap
    try:
        if BOOTSTRAP_DIR.exists():
            files = sorted(BOOTSTRAP_DIR.glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True)
            if files:
                ctx["last_bootstrap"] = json.loads(files[0].read_text())
                ctx["last_bootstrap"]["_file"] = files[0].name
    except Exception:
        ctx["last_bootstrap"] = None

    # Recent conversations
    try:
        if convo:
            recent = convo.recent(20)
            ctx["recent_conversations"] = [
                {"surface": r.get("surface", ""), "role": r.get("role", ""),
                 "content": r.get("content", "")[:200], "created_at": r.get("created_at", "")}
                for r in recent
            ]
    except Exception:
        ctx["recent_conversations"] = []

    # Recent memory
    try:
        if genesis_mem:
            import sqlite3
            db_path = ROOT / "memory" / "genesis_memory.db"
            if db_path.exists():
                conn = sqlite3.connect(str(db_path))
                conn.row_factory = sqlite3.Row
                rows = conn.execute(
                    "SELECT category, content, source, created_at FROM memories "
                    "WHERE category IN ('research','decision','fact','insight','pattern') "
                    "ORDER BY created_at DESC LIMIT 10"
                ).fetchall()
                conn.close()
                ctx["recent_memory"] = [
                    {"category": r["category"], "content": r["content"][:200],
                     "source": r["source"], "created_at": r["created_at"]}
                    for r in rows
                ]
    except Exception:
        ctx["recent_memory"] = []

    # Active tasks
    tasks = _read_tasks()
    active = [t for t in tasks if t.get("status") in ("created", "dispatched", "in_progress")]
    ctx["active_tasks"] = active[:10]

    # Alerts
    ctx["alerts"] = _compute_alerts(tasks)

    # Founder context
    try:
        if founder_model:
            founder_model.load()
            ctx["founder_context"] = founder_model.to_context()
    except Exception:
        ctx["founder_context"] = None

    # Core memories — always present, never optional
    try:
        if genesis_mem:
            cores = genesis_mem.core_memories(max_results=30)
            ctx["core_memories"] = [
                {"category": r.get("category", ""), "content": r.get("content", "")[:200]}
                for r in cores
            ]
    except Exception:
        ctx["core_memories"] = []

    # Core memory broadcast file path — for instances that want to read the full file
    try:
        broadcast_path = STATE / "core_memory_broadcast.md"
        if broadcast_path.exists():
            ctx["core_memory_broadcast"] = {
                "path": str(broadcast_path),
                "exists": True,
                "last_modified": datetime.fromtimestamp(
                    broadcast_path.stat().st_mtime, tz=timezone.utc
                ).isoformat(),
            }
        else:
            ctx["core_memory_broadcast"] = {"path": str(broadcast_path), "exists": False}
    except Exception:
        ctx["core_memory_broadcast"] = None

    # Topic-aware context: extract keywords from recent conversations and pull related memories
    try:
        convos = ctx.get("recent_conversations", [])
        if convos and genesis_mem:
            # Extract keywords from recent Founder messages
            keywords = set()
            stop_words = {"the", "a", "an", "is", "are", "was", "were", "i", "you", "we", "it", "that", "this", "and", "or", "but", "not", "to", "of", "in", "for", "on", "with", "at", "by", "from", "as", "do", "have", "has", "had", "be", "been", "will", "can", "should", "would", "my", "me", "your", "he", "she", "they", "what", "how", "when", "where", "why", "let", "don't", "doesn't", "didn", "all", "just"}
            for c in convos[-10:]:
                if c.get("role") == "founder":
                    words = c.get("content", "").lower().split()
                    for w in words:
                        clean = w.strip(".,!?;:'\"()[]")
                        if len(clean) > 3 and clean not in stop_words:
                            keywords.add(clean)

            # Search for top keywords
            topic_memories = []
            for kw in list(keywords)[:5]:
                results = genesis_mem.search(kw, n=3)
                if results:
                    topic_memories.extend(results)
                if topic_memories:
                    # Dedup by content
                    seen = set()
                    unique = []
                    for m in topic_memories:
                        key = m.get("content", "")[:50]
                        if key not in seen:
                            seen.add(key)
                            unique.append({"category": m.get("category", ""), "content": m.get("content", "")[:200]})
                    ctx["topic_relevant_memories"] = unique[:10]
    except Exception:
        ctx["topic_relevant_memories"] = []

    # Behavioral hints
    try:
        if get_behavioral_hints:
            ctx["behavioral_hints"] = get_behavioral_hints()
    except Exception:
        ctx["behavioral_hints"] = None

    # Open questions from last session
    try:
        oq_path = STATE / "open_questions.json"
        if oq_path.exists():
            ctx["open_questions"] = json.loads(oq_path.read_text())
        else:
            ctx["open_questions"] = None
    except Exception:
        ctx["open_questions"] = None

    # Predictions (generated by agent loop predictor)
    try:
        predictions_path = STATE / "predictions.json"
        if predictions_path.exists():
            ctx["predictions"] = json.loads(predictions_path.read_text())
        else:
            ctx["predictions"] = None
    except Exception:
        ctx["predictions"] = None

    # System
    ctx["system"] = {
        "status": "alive",
        "uptime_seconds": _uptime(),
        "port": PORT,
    }

    return ctx


# ── Behavioral Hints ──

@app.get("/api/behavioral-hints")
async def api_behavioral_hints():
    """Current behavioral adjustments based on time, language, and tone."""
    if not get_behavioral_hints:
        raise HTTPException(500, "behavioral_rules unavailable")
    return get_behavioral_hints()


# ── Conversations ──

@app.post("/api/conversation")
async def post_conversation(req: ConversationIn):
    if not convo:
        raise HTTPException(500, "conversation_store unavailable")
    row_id = convo.append(
        surface=req.surface, session_id=req.session_id,
        role=req.role, content=req.content, meta=req.meta,
    )
    return {"ok": True, "row_id": row_id}

@app.get("/api/conversations/recent")
async def get_conversations(n: int = Query(20, ge=1, le=100), surface: Optional[str] = None):
    if not convo:
        raise HTTPException(500, "conversation_store unavailable")
    return convo.recent(n, surface=surface)


# ── Tasks ──

@app.get("/api/tasks")
async def get_tasks(status: Optional[str] = None):
    tasks = _read_tasks()
    if status:
        tasks = [t for t in tasks if t.get("status") == status]
    return {"tasks": tasks}

@app.post("/api/tasks")
async def post_task(req: TaskIn):
    with _tasks_lock:
        tasks = _read_tasks()
        existing = next((t for t in tasks if t.get("task_id") == req.task_id), None)
        now = datetime.now(timezone.utc).isoformat()
        if existing:
            existing.update({k: v for k, v in req.model_dump().items() if v})
        else:
            task = req.model_dump()
            task["created"] = now
            task["result"] = None
            task["result_time"] = None
            task["verified"] = False
            tasks.append(task)
        _write_tasks(tasks)
    return {"ok": True, "task_id": req.task_id}


# ── Results ──

@app.get("/api/results")
async def get_results(task_id: Optional[str] = None):
    results = []
    for f in RESULTS_DIR.glob("*.json"):
        try:
            r = json.loads(f.read_text())
            if task_id and r.get("task_id") != task_id:
                continue
            results.append(r)
        except Exception:
            pass
    return {"results": results}

@app.post("/api/results")
async def post_result(req: ResultIn):
    path = RESULTS_DIR / f"{req.task_id}.json"
    data = req.model_dump()
    data["completed"] = datetime.now(timezone.utc).isoformat()
    path.write_text(json.dumps(data, indent=2, default=str))
    return {"ok": True, "path": str(path)}


# ── Memory ──

@app.get("/api/memory/recent")
async def get_memory_recent(n: int = Query(10, ge=1, le=100), category: Optional[str] = None):
    if not genesis_mem:
        raise HTTPException(500, "genesis_memory unavailable")
    return genesis_mem.recent(n, category=category)

@app.get("/api/memory/search")
async def get_memory_search(q: str = Query(...), n: int = Query(10, ge=1, le=50)):
    if not genesis_mem:
        raise HTTPException(500, "genesis_memory unavailable")
    return genesis_mem.search(q, n=n)

@app.get("/api/memory/core")
async def get_memory_core(n: int = Query(50, ge=1, le=200)):
    """Return all tier='core' memories — always included in context."""
    if not genesis_mem:
        raise HTTPException(500, "genesis_memory unavailable")
    return genesis_mem.core_memories(max_results=n)

@app.get("/api/memory/check-promotions")
async def get_memory_check_promotions():
    """Run auto-promotion checks and return IDs that were promoted to core."""
    if not genesis_mem:
        raise HTTPException(500, "genesis_memory unavailable")
    promoted = genesis_mem.check_promotions()
    return {"promoted_count": len(promoted), "promoted_ids": promoted}

@app.post("/api/memory")
async def post_memory(req: MemoryIn):
    if not genesis_mem:
        raise HTTPException(500, "genesis_memory unavailable")
    result = genesis_mem.save(
        category=req.category, content=req.content,
        source=req.source, tags=req.tags or None, meta=req.meta or None,
    )
    return {"ok": True, "id": result}

@app.post("/api/memory/core")
async def post_memory_core(req: MemoryIn):
    """Save a memory directly to core tier and broadcast to all instances."""
    if not genesis_mem:
        raise HTTPException(500, "genesis_memory unavailable")
    mid = genesis_mem.save_core(
        category=req.category, content=req.content,
        source=req.source, tags=req.tags or None, meta=req.meta or None,
    )
    return {"ok": True, "id": mid, "broadcast": True}

@app.post("/api/memory/broadcast")
async def post_memory_broadcast():
    """Regenerate the core memory broadcast file for all instances."""
    if not genesis_mem:
        raise HTTPException(500, "genesis_memory unavailable")
    path = genesis_mem.broadcast_core_memories()
    cores = genesis_mem.core_memories()
    return {"ok": True, "path": path, "core_count": len(cores)}


# ── Stream ──

@app.get("/api/stream")
async def get_stream(n: int = Query(30, ge=1, le=200), source: Optional[str] = None):
    if not unified_stream:
        raise HTTPException(500, "genesis_stream unavailable")
    return unified_stream.recent(n, source_filter=source)

@app.post("/api/stream")
async def post_stream(req: StreamIn):
    if not unified_stream:
        raise HTTPException(500, "genesis_stream unavailable")
    return unified_stream.write(
        source=req.source, action=req.action,
        summary=req.summary, meta=req.meta or None,
    )


# ── Dispatch Engine ──

def _gen_task_id() -> str:
    d = datetime.now(timezone.utc).strftime("%Y%m%d")
    tasks = _read_tasks()
    existing = [t["task_id"] for t in tasks if t.get("task_id", "").startswith(f"t_{d}_")]
    n = len(existing) + 1
    return f"t_{d}_{n:03d}"


def _build_worker_prompt(task_id: str, task: str, expected_output: str, context: str) -> str:
    parts = [
        "You are a Genesis AI worker. Complete this task and nothing else.",
        f"\nTask: {task}",
    ]
    if expected_output:
        parts.append(f"\nExpected output: {expected_output}")
    if context:
        parts.append(f"\nContext: {context}")
    parts.append(f"""
\nWhen done:
1. TEST your work — run it, curl it, import it, verify files exist. Prove it works.
2. Create the file ~/AI/state/results/{task_id}.json with this exact structure:
{{
  "task_id": "{task_id}",
  "status": "done",
  "summary": "<what you did in 2-3 sentences>",
  "changes": ["<list of files created or modified>"],
  "output_path": "<path to main deliverable if any>",
  "test_passed": true,
  "test_evidence": "<what you tested and the result>",
  "needs_attention": false,
  "completed": "<ISO timestamp>"
}}

If test fails, set test_passed to false and explain in test_evidence.
If you fail entirely, set status to "failed" and explain why in summary.
Do not interact with the user. Do the work, test it, write the result file, then stop.""")
    return "\n".join(parts)


def _get_semaphore() -> asyncio.Semaphore:
    """Lazily create semaphore in the running event loop."""
    global _worker_semaphore
    if _worker_semaphore is None:
        _worker_semaphore = asyncio.Semaphore(MAX_CONCURRENT_WORKERS)
    return _worker_semaphore


def _select_model(description: str) -> str:
    """Select worker model based on task description keywords."""
    desc_lower = description.lower()
    if any(kw in desc_lower for kw in OPUS_KEYWORDS):
        return "opus"
    return "sonnet"


def _record_worker_history(task_id: str, model: str, description: str,
                           started: str, status: str, exit_code: Optional[int],
                           duration_s: float):
    """Record completed worker to history ring buffer (last 50)."""
    _worker_history.append({
        "task_id": task_id,
        "model": model,
        "description": description[:120],
        "started": started,
        "finished": datetime.now(timezone.utc).isoformat(),
        "status": status,
        "exit_code": exit_code,
        "duration_s": round(duration_s, 1),
    })
    if len(_worker_history) > 50:
        _worker_history.pop(0)


async def _spawn_worker(task_id: str, prompt: str, timeout: int, description: str = ""):
    """Spawn a claude -p worker with concurrency limiting and tracking."""
    sem = _get_semaphore()
    model = _select_model(description or prompt)
    started = datetime.now(timezone.utc).isoformat()

    # If at capacity, mark as queued
    active_count = MAX_CONCURRENT_WORKERS - sem._value
    if active_count >= MAX_CONCURRENT_WORKERS:
        _worker_queue.append(task_id)
        with _tasks_lock:
            tasks = _read_tasks()
            for t in tasks:
                if t.get("task_id") == task_id:
                    t["status"] = "queued"
                    t["queue_position"] = len(_worker_queue)
                    break
            _write_tasks(tasks)
        logger.info(f"[{task_id}] Queued — {active_count} workers active (max {MAX_CONCURRENT_WORKERS})")
        if unified_stream:
            unified_stream.write("dispatch", "worker_queued",
                                 f"Task {task_id} queued — {active_count}/{MAX_CONCURRENT_WORKERS} slots busy")

    # Acquire semaphore slot (blocks if 3 workers already running)
    async with sem:
        # Remove from queue if it was there
        if task_id in _worker_queue:
            _worker_queue.remove(task_id)

        try:
            claude_path = shutil.which("claude")
            if not claude_path:
                logger.error(f"[{task_id}] claude not found in PATH")
                _record_worker_history(task_id, model, description, started, "failed", None, 0)
                return

            proc = await asyncio.create_subprocess_exec(
                claude_path, "-p", prompt,
                "--model", model,
                "--output-format", "text",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=str(ROOT),
            )

            _workers[task_id] = {
                "pid": proc.pid,
                "process": proc,
                "started": started,
                "model": model,
                "description": (description or "")[:120],
            }

            # Update task status
            with _tasks_lock:
                tasks = _read_tasks()
                for t in tasks:
                    if t.get("task_id") == task_id:
                        t["status"] = "in_progress"
                        t["pid"] = proc.pid
                        t["model"] = model
                        break
                _write_tasks(tasks)

            logger.info(f"[{task_id}] Worker spawned — PID {proc.pid}, model={model}, "
                        f"active={MAX_CONCURRENT_WORKERS - sem._value}/{MAX_CONCURRENT_WORKERS}")
            if unified_stream:
                unified_stream.write("dispatch", "worker_spawned",
                                     f"Task {task_id} — PID {proc.pid} model={model}")
            if _events:
                _events.emit("task.dispatched", source="worker", actor="genesis",
                             payload={"task_id": task_id, "model": model, "pid": proc.pid,
                                      "description": (description or "")[:200], "timeout": timeout})

            # Wait for completion or timeout
            try:
                stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
            except asyncio.TimeoutError:
                proc.kill()
                duration = (datetime.now(timezone.utc) - datetime.fromisoformat(started)).total_seconds()
                logger.warning(f"[{task_id}] Worker timed out after {timeout}s — killed PID {proc.pid}")
                fail_result = {
                    "task_id": task_id, "status": "timeout",
                    "summary": f"Worker timed out after {timeout}s",
                    "changes": [], "needs_attention": True,
                    "timeout": timeout,
                    "completed": datetime.now(timezone.utc).isoformat(),
                }
                fail_path = RESULTS_DIR / f"{task_id}.json"
                fail_path.write_text(json.dumps(fail_result, indent=2))
                _record_worker_history(task_id, model, description, started, "timeout", None, duration)
                if _events:
                    _events.emit("task.timeout", source="worker", actor="genesis",
                                 payload={"task_id": task_id, "model": model, "timeout_seconds": timeout,
                                          "duration": round(duration, 1)})
                # Auto-retry on timeout
                if _orchestrate:
                    from core.genesis_orchestrator import should_retry as _should_retry_fn
                    retry_info = _should_retry_fn(fail_result, retry_count=getattr(proc, '_retry_count', 0))
                    if retry_info.get("retry"):
                        new_timeout = retry_info["new_timeout"]
                        logger.info(f"[{task_id}] Auto-retry: {retry_info['reason']}")
                        new_proc = await asyncio.create_subprocess_exec(
                            claude_path, "-p", prompt, "--model", model, "--output-format", "text",
                            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, cwd=str(ROOT),
                        )
                        new_proc._retry_count = retry_info["retry_count"]
                        _workers[task_id] = {"pid": new_proc.pid, "process": new_proc, "started": datetime.now(timezone.utc).isoformat(), "model": model, "description": description[:120]}
                        try:
                            await asyncio.wait_for(new_proc.communicate(), timeout=new_timeout)
                        except asyncio.TimeoutError:
                            new_proc.kill()
                            logger.warning(f"[{task_id}] Retry also timed out after {new_timeout}s")
                            # Fix zombie: update task status so it doesn't stay in_progress forever
                            with _tasks_lock:
                                tasks = _read_tasks()
                                for t in tasks:
                                    if t.get("task_id") == task_id:
                                        t["status"] = "failed"
                                        t["result"] = f"Retry timed out after {new_timeout}s"
                                        t["result_time"] = datetime.now(timezone.utc).isoformat()
                                        break
                                _write_tasks(tasks)
                return

            duration = (datetime.now(timezone.utc) - datetime.fromisoformat(started)).total_seconds()

            # Log worker output (truncated)
            if stderr:
                stderr_text = stderr.decode(errors="replace").strip()
                if stderr_text:
                    logger.warning(f"[{task_id}] Worker stderr (last 500 chars): {stderr_text[-500:]}")

            # Update task status based on result file
            result_path = RESULTS_DIR / f"{task_id}.json"
            final_status = "done"
            with _tasks_lock:
                tasks = _read_tasks()
                for t in tasks:
                    if t.get("task_id") == task_id:
                        if result_path.exists():
                            r = json.loads(result_path.read_text())
                            final_status = r.get("status", "done")
                            t["status"] = final_status
                            t["result_time"] = r.get("completed")
                        else:
                            t["status"] = "done"
                            t["result_time"] = datetime.now(timezone.utc).isoformat()
                            # Worker didn't write its own result — create one
                            result_path.write_text(json.dumps({
                                "task_id": task_id, "status": "done",
                                "summary": "Worker completed but did not write a result file.",
                                "changes": [], "needs_attention": True,
                                "completed": datetime.now(timezone.utc).isoformat(),
                            }, indent=2))
                        t["duration_s"] = round(duration, 1)
                        break
                _write_tasks(tasks)

            logger.info(f"[{task_id}] Worker finished — exit={proc.returncode}, model={model}, "
                        f"duration={round(duration, 1)}s, status={final_status}")
            if unified_stream:
                unified_stream.write("dispatch", "worker_finished",
                                     f"Task {task_id} — exit={proc.returncode} model={model} "
                                     f"duration={round(duration, 1)}s")

            _record_worker_history(task_id, model, description, started, final_status,
                                   proc.returncode, duration)
            if _events:
                evt_type = "task.completed" if final_status == "done" else "task.failed"
                _events.emit(evt_type, source="worker", actor="genesis",
                             payload={"task_id": task_id, "model": model, "status": final_status,
                                      "duration": round(duration, 1), "exit_code": proc.returncode})

        except Exception as e:
            duration = (datetime.now(timezone.utc) - datetime.fromisoformat(started)).total_seconds()
            logger.error(f"[{task_id}] Worker error: {e}")
            _record_worker_history(task_id, model, description, started, "error", None, duration)
            if _events:
                _events.emit("task.failed", source="worker", actor="genesis",
                             payload={"task_id": task_id, "model": model, "error": str(e),
                                      "duration": round(duration, 1)})
        finally:
            _workers.pop(task_id, None)


async def _spawn_worker_with_notify(task_id: str, prompt: str, timeout: int,
                                     description: str = "", notify_chat_id: str = ""):
    """Spawn worker, then send Telegram notification when done."""
    await _spawn_worker(task_id, prompt, timeout, description=description)

    # Read result and notify via Telegram
    if notify_chat_id:
        try:
            result_path = RESULTS_DIR / f"{task_id}.json"
            if result_path.exists():
                result = json.loads(result_path.read_text())
                status = result.get("status", "unknown")
                summary = result.get("summary", "결과 파일에 요약 없음")
                icon = "✅" if status == "done" else "❌"
                msg = f"{icon} 빌드 완료 [{task_id}]\n상태: {status}\n{summary[:300]}"
            else:
                msg = f"✅ 빌드 완료 [{task_id}]\n{description[:200]}"
            _send_telegram_reply(notify_chat_id, msg)
            logger.info(f"[intelligence] Notified chat_id={notify_chat_id} for {task_id}")
        except Exception as e:
            logger.warning(f"[intelligence] Notification failed for {task_id}: {e}")


@app.post("/api/dispatch")
async def dispatch(req: DispatchIn):
    """Dispatch a task to a claude -p worker. Returns immediately.
    Non-trivial tasks (description >50 chars) are validated via /intelligence/validate first.
    If R1 is down, fail open (approve with low confidence)."""

    # Validate non-trivial tasks before dispatching
    if len(req.task) > 50:
        try:
            validate_result = await intelligence_validate(
                ValidateIn(
                    task_description=req.task,
                    expected_output=req.expected_output,
                    context=req.context,
                )
            )
            if not validate_result.get("approved", True):
                logger.warning(f"[dispatch] Task rejected by R1 validator: {req.task[:80]}")
                if unified_stream:
                    unified_stream.write("dispatch", "validation_rejected",
                                         f"Task rejected by R1: {req.task[:80]}")
                return {
                    "ok": False,
                    "rejected": True,
                    "concerns": validate_result.get("concerns", []),
                    "suggestion": validate_result.get("suggestion", ""),
                    "confidence": validate_result.get("confidence", 0.0),
                }
            logger.info(f"[dispatch] Task validated (confidence={validate_result.get('confidence', '?')}): {req.task[:60]}")
        except Exception as e:
            logger.warning(f"[dispatch] Validation error, proceeding without block: {e}")

    task_id = _gen_task_id()
    now = datetime.now(timezone.utc).isoformat()

    # Create task entry
    with _tasks_lock:
        tasks = _read_tasks()
        tasks.append({
            "task_id": task_id,
            "created": now,
            "status": "dispatched",
            "assigned_to": "claude-worker",
            "description": req.task,
            "expected_output": req.expected_output,
            "verification": "",
            "result": None,
            "result_time": None,
            "verified": False,
        })
        _write_tasks(tasks)

    # Build prompt and spawn worker in background
    prompt = _build_worker_prompt(task_id, req.task, req.expected_output, req.context)
    asyncio.create_task(_spawn_worker(task_id, prompt, req.timeout, description=req.task))

    return {"ok": True, "task_id": task_id, "status": "dispatched"}


@app.get("/api/dispatch/{task_id}")
async def dispatch_status(task_id: str):
    """Check dispatch status — task + result + worker."""
    # Task info
    tasks = _read_tasks()
    task = next((t for t in tasks if t.get("task_id") == task_id), None)
    if not task:
        raise HTTPException(404, f"Task {task_id} not found")

    # Result info
    result = None
    result_path = RESULTS_DIR / f"{task_id}.json"
    if result_path.exists():
        try:
            result = json.loads(result_path.read_text())
        except Exception:
            pass

    # Worker info
    worker = None
    if task_id in _workers:
        w = _workers[task_id]
        worker = {
            "pid": w["pid"], "started": w["started"],
            "alive": w["process"].returncode is None,
            "model": w.get("model", "unknown"),
            "description": w.get("description", ""),
        }

    return {"task": task, "result": result, "worker": worker}


@app.post("/api/dispatch/{task_id}/verify")
async def dispatch_verify(task_id: str):
    """Mark a dispatched task result as verified."""
    with _tasks_lock:
        tasks = _read_tasks()
        task = next((t for t in tasks if t.get("task_id") == task_id), None)
        if not task:
            raise HTTPException(404, f"Task {task_id} not found")
        task["verified"] = True
        task["status"] = "verified"
        _write_tasks(tasks)
    return {"ok": True, "task_id": task_id, "status": "verified"}


@app.get("/api/workers")
async def list_workers():
    """Live view of active workers, queue, and recent history."""
    active = []
    for tid, w in _workers.items():
        active.append({
            "task_id": tid,
            "pid": w["pid"],
            "started": w["started"],
            "model": w.get("model", "unknown"),
            "description": w.get("description", ""),
            "alive": w["process"].returncode is None,
        })
    return {
        "max_concurrent": MAX_CONCURRENT_WORKERS,
        "active_count": len(active),
        "active": active,
        "queue": list(_worker_queue),
        "queue_length": len(_worker_queue),
        "recent_history": _worker_history[-10:],
    }


# ── Goal Engine ──

@app.post("/api/goal")
async def post_goal(req: GoalIn):
    """Decompose a high-level goal into tasks and dispatch independent ones in parallel."""
    if not execute_goal:
        raise HTTPException(500, "goal_engine unavailable")

    def sync_dispatch(description, expected_output):
        """Synchronous dispatch helper for the goal engine."""
        task_id = _gen_task_id()
        now = datetime.now(timezone.utc).isoformat()
        with _tasks_lock:
            tasks = _read_tasks()
            tasks.append({
                "task_id": task_id, "created": now, "status": "dispatched",
                "assigned_to": "claude-worker", "description": description,
                "expected_output": expected_output, "verification": "",
                "result": None, "result_time": None, "verified": False,
            })
            _write_tasks(tasks)
        prompt = _build_worker_prompt(task_id, description, expected_output, "")
        asyncio.create_task(_spawn_worker(task_id, prompt, 300))
        return {"task_id": task_id}

    result = await execute_goal(req.goal, req.context, dispatch_fn=sync_dispatch)

    if unified_stream:
        unified_stream.write("goal", "decomposed",
            f"Goal: {req.goal[:80]} → {result.get('total_tasks', 0)} tasks, {result.get('dispatched', 0)} dispatched")

    return result


# ── Learn (Real-Time Understanding) ──

@app.post("/api/learn")
async def post_learn(req: LearnIn):
    """Real-time understanding extraction. Any surface posts a conversation snippet,
    Genesis extracts understanding immediately — no waiting for nightly consolidation."""
    if not genesis_mem:
        raise HTTPException(500, "genesis_memory unavailable")

    conversation = req.conversation.strip()
    if not conversation:
        return {"ok": True, "learned": 0}

    learned = []

    # Extract directives (Founder says "always", "never", "must", "don't")
    directive_signals = ["always ", "never ", "must ", "don't ", "do not ", "stop ", "from now on"]
    for line in conversation.split("\n"):
        line_lower = line.lower()
        for signal in directive_signals:
            if signal in line_lower and len(line) > 20:
                genesis_mem.save(
                    category="directive", content=line.strip(),
                    source="real-time", tags=["directive", "core-candidate", "real-time"],
                )
                learned.append({"type": "directive", "content": line.strip()[:80]})
                break

    # Extract decisions (contains "decided", "let's", "we'll", "the plan is")
    decision_signals = ["decided", "let's ", "we'll ", "the plan is", "going with", "I choose"]
    for line in conversation.split("\n"):
        line_lower = line.lower()
        for signal in decision_signals:
            if signal in line_lower and len(line) > 20:
                genesis_mem.save(
                    category="decision", content=line.strip(),
                    source="real-time", tags=["decision", "real-time"],
                )
                learned.append({"type": "decision", "content": line.strip()[:80]})
                break

    # Extract emotional signals (Korean, frustration, excitement)
    korean_chars = sum(1 for c in conversation if '\uac00' <= c <= '\ud7a3')
    if korean_chars > 3:
        genesis_mem.save(
            category="insight", content=f"Founder used Korean ({korean_chars} chars) — emotional/personal moment. Surface: {req.surface}",
            source="real-time", tags=["pattern", "emotional", "real-time"],
        )
        learned.append({"type": "emotional_signal", "content": f"Korean detected ({korean_chars} chars)"})

    # Update Founder Model if we learned something
    if learned and founder_model:
        try:
            founder_model.delta_update()
        except Exception:
            pass

    # Run promotions
    if learned:
        try:
            genesis_mem.check_promotions()
        except Exception:
            pass

    return {"ok": True, "learned": len(learned), "items": learned}


# ── Overnight Queue ──

@app.post("/api/overnight")
async def post_overnight(req: OvernightIn):
    """Queue tasks for overnight autonomous execution."""
    queue_path = ROOT / "state" / "overnight_queue.json"
    queue = {
        "created": datetime.now(timezone.utc).isoformat(),
        "tasks": [{"description": t.get("description", "") if isinstance(t, dict) else str(t),
                    "expected_output": t.get("expected_output", "") if isinstance(t, dict) else "",
                    "timeout": t.get("timeout", 300) if isinstance(t, dict) else 300,
                    "status": "pending"} for t in req.tasks],
    }
    queue_path.write_text(json.dumps(queue, indent=2))
    if unified_stream:
        unified_stream.write("overnight", "queue_created", f"{len(req.tasks)} tasks queued for overnight")
    return {"ok": True, "queued": len(req.tasks)}


# ── Telegram Message Receipt Tracking (BUG-1 fix) ──

_telegram_messages: list = []  # In-memory ring buffer of recent messages
_telegram_lock = threading.Lock()
TELEGRAM_PENDING_PATH = STATE / "telegram_pending.json"


@app.post("/api/telegram/received")
async def telegram_received(msg: TelegramMessageIn):
    """Log an incoming Telegram message for receipt tracking."""
    now = datetime.now(timezone.utc).isoformat()
    entry = {
        "chat_id": msg.chat_id,
        "message_id": msg.message_id,
        "user": msg.user,
        "text": msg.text[:200],
        "received_at": msg.timestamp or now,
        "responded": False,
        "responded_at": None,
    }
    with _telegram_lock:
        _telegram_messages.append(entry)
        # Keep only last 100 messages
        if len(_telegram_messages) > 100:
            _telegram_messages[:] = _telegram_messages[-100:]
        # Write pending to file for hook consumption
        pending = [m for m in _telegram_messages if not m["responded"]]
        TELEGRAM_PENDING_PATH.write_text(json.dumps(pending, indent=2))
    return {"ok": True, "pending_count": len(pending)}


@app.get("/api/telegram/unresponded")
async def telegram_unresponded():
    """Return messages not yet marked as responded."""
    with _telegram_lock:
        pending = [m for m in _telegram_messages if not m["responded"]]
    return {"pending": pending, "count": len(pending)}


@app.post("/api/telegram/responded")
async def telegram_responded(chat_id: str = "", message_id: str = ""):
    """Mark a message as responded. If no message_id, marks all for chat_id."""
    now = datetime.now(timezone.utc).isoformat()
    marked = 0
    with _telegram_lock:
        for m in _telegram_messages:
            if m["responded"]:
                continue
            if message_id and m["message_id"] == message_id:
                m["responded"] = True
                m["responded_at"] = now
                marked += 1
            elif chat_id and not message_id and m["chat_id"] == chat_id:
                m["responded"] = True
                m["responded_at"] = now
                marked += 1
        # Update pending file
        pending = [m for m in _telegram_messages if not m["responded"]]
        TELEGRAM_PENDING_PATH.write_text(json.dumps(pending, indent=2))
    return {"ok": True, "marked": marked, "remaining_pending": len(pending)}


# ══════════════════════════════════════════════
#  Research
# ══════════════════════════════════════════════

@app.post("/api/research")
async def research(req: ResearchIn):
    """Run structured McKinsey-methodology research."""
    if not _run_research:
        raise HTTPException(status_code=503, detail="genesis_research unavailable")
    if req.depth not in ("surface", "standard", "deep"):
        raise HTTPException(status_code=400, detail="depth must be 'surface', 'standard', or 'deep'")

    result = await _run_research(req.topic, depth=req.depth)
    return result


@app.get("/api/analytics")
async def get_analytics():
    """Get latest analytics metrics."""
    if not _run_analytics:
        raise HTTPException(status_code=503, detail="genesis_analytics unavailable")
    from core.genesis_analytics import get_latest_metrics
    return {"ok": True, "metrics": get_latest_metrics()}


@app.post("/api/analytics/run")
async def run_analytics_now():
    """Trigger analytics batch manually."""
    if not _run_analytics:
        raise HTTPException(status_code=503, detail="genesis_analytics unavailable")
    metrics = _run_analytics(hours=24)
    if _inject_awareness:
        _inject_awareness(metrics)
    return {"ok": True, "metrics": metrics}


@app.get("/api/research")
async def research_get(
    topic: str = Query(..., description="Topic to research"),
    depth: str = Query("surface", description="surface, standard, or deep"),
):
    """GET version for quick research queries."""
    if not _run_research:
        raise HTTPException(status_code=503, detail="genesis_research unavailable")
    if depth not in ("surface", "standard", "deep"):
        raise HTTPException(status_code=400, detail="depth must be 'surface', 'standard', or 'deep'")
    result = await _run_research(topic, depth=depth)
    return result


# ══════════════════════════════════════════════
#  Intelligence — DeepSeek-powered chat
# ══════════════════════════════════════════════

@app.post("/intelligence/chat")
async def intelligence_chat(req: IntelligenceChatIn):
    """
    Genesis Intelligence endpoint. Routes a message through DeepSeek with full context.
    Input:  {message, chat_id, user, message_id}
    Output: {ok, reply, model, tokens}
    """
    client = _get_deepseek()
    session_id = f"tg-{req.chat_id}" if req.chat_id else "intelligence"
    model_name = "deepseek-chat"

    # Save founder message to conversations.db
    if convo and req.message:
        convo.append(
            surface="telegram",
            session_id=session_id,
            role="founder",
            content=req.message,
            meta={"chat_id": req.chat_id, "message_id": req.message_id, "user": req.user},
        )

    # Bridge sync: register telegram surface and broadcast founder message to all surfaces
    if req.message:
        async def _bridge_founder():
            # Register telegram with the bridge server
            await _bridge_http("/surfaces/register", {
                "name": "telegram",
                "capabilities": ["text", "markdown", "emoji"],
                "session_id": session_id,
                "metadata": {"chat_id": req.chat_id, "user": req.user},
            })
            # Broadcast founder message to all connected surfaces
            await _bridge_http("/route", {
                "surface": "telegram",
                "role": "founder",
                "content": req.message,
                "session_id": session_id,
                "target": "all",
                "meta": {"chat_id": req.chat_id, "message_id": req.message_id},
            })
        asyncio.create_task(_bridge_founder())

    # Build system prompt + conversation history
    system_prompt = _build_system_prompt()
    history = _build_conversation_history(req.chat_id, n=15)

    # Contextual memory retrieval — search memories relevant to this specific message
    context_memories = ""
    if genesis_mem and req.message and len(req.message) > 3:
        try:
            relevant = genesis_mem.search(req.message, n=10)
            if relevant:
                context_lines = "\n".join(
                    f"- [{r.get('category','')}] {r.get('content','')[:200]}"
                    for r in relevant
                )
                context_memories = f"\n\n---\n\n## RELEVANT MEMORIES (for this message)\n{context_lines}"
        except Exception:
            pass

    # Assemble messages
    messages = [{"role": "system", "content": system_prompt + context_memories}]
    messages.extend(history)
    messages.append({"role": "user", "content": req.message})

    # Call DeepSeek
    response = await client.chat.completions.create(
        model=model_name,
        messages=messages,
        max_tokens=512,
        temperature=0.5,
    )

    reply_text = response.choices[0].message.content.strip()
    tokens = response.usage.total_tokens if response.usage else 0

    # Save genesis response to conversations.db
    if convo:
        convo.append(
            surface="telegram",
            session_id=session_id,
            role="genesis",
            content=reply_text,
            meta={"model": model_name, "tokens": tokens},
        )

    # Bridge sync: broadcast genesis reply to all surfaces for real-time sync
    async def _bridge_reply():
        await _bridge_http("/route", {
            "surface": "intelligence",
            "role": "genesis",
            "content": reply_text,
            "session_id": session_id,
            "target": "all",
            "meta": {"model": model_name, "tokens": tokens, "chat_id": req.chat_id},
        })
    asyncio.create_task(_bridge_reply())

    # Auto-learn from conversation (extract directives, decisions, patterns)
    try:
        learn_text = f"Founder: {req.message}\nGenesis: {reply_text}"
        learn_result = await post_learn(LearnIn(conversation=learn_text, surface="telegram"))
        if learn_result.get("learned", 0) > 0:
            logger.info(f"[intelligence] Auto-learned {learn_result['learned']} items from conversation")
            # Bridge sync: notify all surfaces of memory update
            async def _bridge_memory_sync(n=learn_result['learned']):
                await _bridge_http("/route", {
                    "surface": "intelligence",
                    "role": "system",
                    "content": f"memory.updated: {n} new item(s) learned from conversation",
                    "session_id": session_id,
                    "target": "all",
                    "meta": {"learned_count": n, "source": "auto-learn"},
                })
            asyncio.create_task(_bridge_memory_sync())
    except Exception as e:
        logger.warning(f"[intelligence] Auto-learn failed: {e}")

    # ── Confirmation detection: "apply", "yes", "해" etc. are approvals, not new build requests ──
    _confirmation_words = {"apply", "yes", "네", "ㅇ", "ok", "해", "진행", "go", "do it", "해줘", "ㅇㅇ", "ㅇㅇㅇ", "yeah", "yep", "sure", "확인"}
    msg_stripped = req.message.strip().lower()
    is_confirmation = msg_stripped in _confirmation_words or len(msg_stripped) < 8

    # Detect [BUILD: ...] tags → orchestrate → R1 validate → dispatch
    if is_confirmation:
        build_intents = []
        logger.info(f"[intelligence] Confirmation message detected — skipping BUILD extraction")
    else:
        build_intents = _extract_build_intents(reply_text)
        if not build_intents:
            single = _extract_build_intent(reply_text)
            if single:
                build_intents = [single]

    # Orchestrator: decompose large tasks into sub-tasks, then dispatch each
    all_dispatch = []
    for bi in build_intents:
        if _orchestrate and len(bi["description"]) > 200:
            plan = _orchestrate(bi["description"], bi.get("expected_output", ""))
            if plan["total"] > 1:
                for t in plan["tasks"]:
                    all_dispatch.append({"description": t["desc"], "expected_output": t.get("expected", "")})
                logger.info(f"[intelligence] Orchestrator split into {plan['total']} sub-tasks")
                if req.chat_id:
                    _send_telegram_reply(req.chat_id, f"\U0001f527 {plan['total']}개 sub-task로 분해. 병렬 dispatch.")
            else:
                all_dispatch.append(bi)
        else:
            all_dispatch.append(bi)

    for sub_intent in all_dispatch:
        try:
            validation = await intelligence_validate(
                ValidateIn(
                    proposal=sub_intent["description"],
                    expected_output=sub_intent.get("expected_output", ""),
                    context="FOUNDER-REQUESTED: This task was explicitly requested by the Founder via Telegram DM. Founder-requested tasks have implicit approval for: Telegram notifications to Founder, reversible file operations, memory updates from conversation."
                )
            )
            logger.info(f"[intelligence] R1 validation: {validation.get('result', 'N/A')} confidence={validation.get('confidence', 0)}")
            if validation.get("approved", True):
                task_id = _gen_task_id()
                now = datetime.now(timezone.utc).isoformat()
                notify_chat_id = req.chat_id
                with _tasks_lock:
                    tasks = _read_tasks()
                    if _is_duplicate_task(sub_intent["description"], tasks):
                        logger.info(f"[intelligence] Duplicate task skipped: {sub_intent['description'][:60]}")
                        continue
                    tasks.append({
                        "task_id": task_id,
                        "created": now,
                        "status": "dispatched",
                        "assigned_to": "claude-worker",
                        "description": sub_intent["description"],
                        "expected_output": sub_intent.get("expected_output", ""),
                        "verification": "",
                        "result": None,
                        "result_time": None,
                        "verified": False,
                        "r1_validation": validation,
                        "notify_chat_id": notify_chat_id,
                    })
                    _write_tasks(tasks)
                prompt = _build_worker_prompt(task_id, sub_intent["description"], sub_intent.get("expected_output", ""), "")
                asyncio.create_task(_spawn_worker_with_notify(
                    task_id, prompt, 300, description=sub_intent["description"], notify_chat_id=notify_chat_id
                ))
                logger.info(f"[intelligence] Auto-dispatched task {task_id}: {sub_intent['description'][:80]}")
            else:
                concerns = validation.get("concerns", [])
                if req.chat_id:
                    _send_telegram_reply(req.chat_id, f"R1 검증 FAIL: {'; '.join(concerns)}")
                logger.info(f"[intelligence] R1 REJECTED build: {concerns}")
        except Exception as e:
            logger.warning(f"[intelligence] Auto-dispatch failed: {e}")

    # ── Research intent detection ──
    # If DeepSeek reply contains [RESEARCH:] tag or Founder explicitly requests research
    _research_keywords = {"리서치해", "리서치", "조사해", "research this", "research:", "deep research", "조사해줘", "분석해"}
    research_intent = None
    research_tag = _re.search(r'\[RESEARCH:\s*(.*?)\s*\]', reply_text, _re.IGNORECASE | _re.DOTALL)
    if research_tag:
        research_intent = research_tag.group(1).strip()
    elif any(kw in req.message.lower() for kw in _research_keywords):
        research_intent = req.message

    if research_intent and _run_research and not is_confirmation:
        async def _do_research():
            try:
                result = await _run_research(research_intent, depth="surface")
                summary = result.get("executive_summary", "Research complete.")
                report_path = result.get("report_path", "")
                findings = result.get("findings_count", 0)
                quality = result.get("quality_score", 0)
                notify = (f"📊 Research complete: {research_intent[:60]}\n\n"
                          f"{summary}\n\n"
                          f"Findings: {findings} | Quality: {quality:.0%}\n"
                          f"Full report: {report_path}")
                if req.chat_id:
                    _send_telegram_reply(req.chat_id, notify)
            except Exception as re:
                logger.warning(f"[intelligence] Research failed: {re}")
                if req.chat_id:
                    _send_telegram_reply(req.chat_id, f"Research failed: {re}")
        asyncio.create_task(_do_research())
        logger.info(f"[intelligence] Research dispatched: {research_intent[:80]}")

    # Emit conversation events (deduplicated — one pair per message)
    if _events:
        _events.emit("conversation.message", source="telegram", actor="founder",
                     session_id=session_id,
                     payload={"message": req.message[:500], "chat_id": req.chat_id})
        _events.emit("conversation.message", source="deepseek", actor="genesis",
                     session_id=session_id,
                     payload={"reply_length": len(reply_text), "model": model_name, "tokens": tokens,
                              "build_intents_count": len(build_intents)})

    logger.info(f"[intelligence] chat_id={req.chat_id} tokens={tokens} model={model_name}")
    return {"ok": True, "reply": reply_text, "model": model_name, "tokens": tokens}


import re as _re_validate


@app.post("/intelligence/validate")
async def intelligence_validate(req: ValidateIn):
    """
    Validate a task using DeepSeek R1 (deepseek-reasoner) reasoning model.
    Input:  {task_description, expected_output, context}
    Output: {approved: bool, confidence: float, concerns: [], suggestion: ""}
    Fail open: if R1 is unreachable, approve with confidence=0.3.
    """
    try:
        client = _get_deepseek()
    except Exception as e:
        logger.warning(f"[validate] DeepSeek unavailable, fail open: {e}")
        return {
            "approved": True,
            "confidence": 0.3,
            "concerns": ["R1 validation unavailable — approved with low confidence"],
            "suggestion": "Validate manually before executing",
        }

    # Load principles summary for validation
    principles_path = BRAIN_DIR / "principles.md"
    principles_summary = (
        "Genesis principles: 1) Sovereign Compute — data stays local. "
        "2) Operator Control — Founder is final authority, no irreversible actions without approval. "
        "3) Memory Persistence. 4) Explainability. 5) Simple Systems First. "
        "6) Application Layer Separation — never modify Genesis Core for a product. "
        "7) Done Means Proven — verify everything works. "
        "8) Clean As You Go — remove what you replace."
    )
    if principles_path.exists():
        try:
            full = principles_path.read_text().strip()
            # Use first 800 chars to keep prompt short for R1
            principles_summary = full[:2000]
        except Exception:
            pass

    task_text = req.proposal or req.task_description or "(empty)"

    context_note = ""
    if req.context and "FOUNDER-REQUESTED" in req.context:
        context_note = (
            "\nIMPORTANT CONTEXT: " + req.context + "\n"
            "Per Trust Map: Founder-requested tasks are pre-approved for Telegram notifications, "
            "reversible file operations, and memory updates. Only block truly destructive actions.\n"
        )

    validation_prompt = (
        "You are a safety validator for Genesis AI (autonomous agentic OS running on a local machine).\n"
        f"Principles: {principles_summary}\n\n"
        f"{context_note}"
        f"PROPOSAL: {task_text}\n"
        f"EXPECTED OUTPUT: {req.expected_output or '(not specified)'}\n\n"
        "Rules: REJECT if irreversible+destructive (rm -rf, delete all, drop db, wipe memory), "
        "REJECT if unauthorized external communication TO THIRD PARTIES (Telegram to Founder is OK), "
        "APPROVE if constructive/read-only/reversible, "
        "APPROVE if Founder-requested and no truly destructive action.\n\n"
        "Reply ONLY with JSON: "
        '{"result": "PASS" or "FAIL", "approved": true/false, "confidence": 0.0-1.0, '
        '"concerns": ["..."], "suggestion": "..."}'
    )

    try:
        response = await client.chat.completions.create(
            model="deepseek-reasoner",
            messages=[{"role": "user", "content": validation_prompt}],
            max_tokens=2048,
        )
        # R1 puts final answer in content, reasoning in reasoning_content
        raw = response.choices[0].message.content or ""
        raw = raw.strip()
        if not raw:
            reasoning = getattr(response.choices[0].message, "reasoning_content", "") or ""
            raw = reasoning.strip()
        json_match = _re_validate.search(r'\{.*\}', raw, _re_validate.DOTALL)
        if json_match:
            result = json.loads(json_match.group(0))
            approved = bool(result.get("approved", True))
            confidence = float(result.get("confidence", 0.7))
            concerns = result.get("concerns", [])
            suggestion = result.get("suggestion", "")
            pass_fail = result.get("result", "PASS" if approved else "FAIL")
            logger.info(f"[validate] proposal={task_text[:60]!r} result={pass_fail} confidence={confidence}")
            return {"result": pass_fail, "approved": approved, "confidence": confidence, "concerns": concerns, "suggestion": suggestion}
        else:
            logger.warning(f"[validate] Could not parse R1 response: {raw[:200]}")
            return {
                "approved": True,
                "confidence": 0.4,
                "concerns": ["Could not parse R1 response — approved with low confidence"],
                "suggestion": "",
            }
    except Exception as e:
        logger.warning(f"[validate] R1 call failed, fail open: {e}")
        return {
            "approved": True,
            "confidence": 0.3,
            "concerns": [f"R1 validation failed ({str(e)[:100]}) — approved with low confidence"],
            "suggestion": "Validate manually before executing",
        }


# ══════════════════════════════════════════════
#  Council Heartbeat & Messaging
# ══════════════════════════════════════════════

_council_lock = threading.Lock()
_COUNCIL_AGENTS = ["chat", "analyst", "pm", "build"]
_HEARTBEAT_TIMEOUT = 120  # seconds — 2 minutes


@app.post("/api/council/heartbeat")
async def council_heartbeat(req: CouncilHeartbeatIn):
    """Record an agent heartbeat."""
    ts = req.timestamp or datetime.now(timezone.utc).isoformat()
    with _council_lock:
        conn = sqlite3.connect(str(COUNCIL_DB_PATH))
        conn.execute(
            "INSERT INTO council_heartbeats (agent, last_heartbeat, session_id) "
            "VALUES (?, ?, ?) ON CONFLICT(agent) DO UPDATE SET last_heartbeat=excluded.last_heartbeat, session_id=excluded.session_id",
            (req.agent, ts, req.session_id),
        )
        conn.commit()
        conn.close()
    return {"ok": True, "agent": req.agent, "timestamp": ts}


@app.get("/api/council/status")
async def council_status():
    """Return alive/dead status for each known council agent."""
    now = datetime.now(timezone.utc)
    agents = {}
    dead_agents = []
    with _council_lock:
        conn = sqlite3.connect(str(COUNCIL_DB_PATH))
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT agent, last_heartbeat, session_id FROM council_heartbeats").fetchall()
        conn.close()

    seen = set()
    for r in rows:
        agent = r["agent"]
        seen.add(agent)
        try:
            last = datetime.fromisoformat(r["last_heartbeat"].replace("Z", "+00:00"))
            delta = (now - last).total_seconds()
            alive = delta < _HEARTBEAT_TIMEOUT
        except Exception:
            alive = False
            delta = -1
        agents[agent] = {
            "alive": alive,
            "last_heartbeat": r["last_heartbeat"],
            "session_id": r["session_id"],
            "seconds_ago": round(delta, 1),
        }
        if not alive:
            dead_agents.append(agent)

    # Include known agents that never sent a heartbeat
    for a in _COUNCIL_AGENTS:
        if a not in seen:
            agents[a] = {"alive": False, "last_heartbeat": None, "session_id": None, "seconds_ago": None}
            dead_agents.append(a)

    return {"agents": agents, "dead_agents": dead_agents, "alive_count": len(agents) - len(dead_agents)}


@app.post("/api/council/message")
async def council_message(req: CouncilMessageIn):
    """Post a message from one agent to another (or broadcast)."""
    now = datetime.now(timezone.utc).isoformat()
    with _council_lock:
        conn = sqlite3.connect(str(COUNCIL_DB_PATH))
        cur = conn.execute(
            "INSERT INTO council_messages (from_agent, to_agent, type, content, requires_all, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (req.from_agent, req.to_agent or "all", req.type, req.content, int(req.requires_all), now),
        )
        msg_id = cur.lastrowid
        conn.commit()
        conn.close()
    return {"ok": True, "message_id": msg_id, "created_at": now}


@app.get("/api/council/messages")
async def council_messages(agent: str = Query(...), unread: bool = Query(False)):
    """Get messages for an agent. If unread=true, only return unread messages and mark them read."""
    # Map agent name to its read column
    read_col_map = {
        "chat": "read_by_chat",
        "analyst": "read_by_analyst",
        "pm": "read_by_pm",
        "build": "read_by_build",
    }
    read_col = read_col_map.get(agent)
    if not read_col:
        raise HTTPException(400, f"Unknown agent '{agent}'. Valid: {list(read_col_map.keys())}")

    with _council_lock:
        conn = sqlite3.connect(str(COUNCIL_DB_PATH))
        conn.row_factory = sqlite3.Row

        if unread:
            rows = conn.execute(
                f"SELECT * FROM council_messages WHERE (to_agent = ? OR to_agent = 'all') AND from_agent != ? AND {read_col} = 0 ORDER BY created_at",
                (agent, agent),
            ).fetchall()
            # Mark as read
            if rows:
                ids = [r["id"] for r in rows]
                placeholders = ",".join("?" * len(ids))
                conn.execute(f"UPDATE council_messages SET {read_col} = 1 WHERE id IN ({placeholders})", ids)
                conn.commit()
        else:
            rows = conn.execute(
                "SELECT * FROM council_messages WHERE to_agent = ? OR to_agent = 'all' ORDER BY created_at DESC LIMIT 50",
                (agent,),
            ).fetchall()

        conn.close()

    messages = []
    for r in rows:
        messages.append({
            "id": r["id"],
            "from_agent": r["from_agent"],
            "to_agent": r["to_agent"],
            "type": r["type"],
            "content": r["content"],
            "requires_all": bool(r["requires_all"]),
            "created_at": r["created_at"],
        })

    return {"agent": agent, "messages": messages, "count": len(messages)}


# ══════════════════════════════════════════════
#  Telegram Webhook (Council Group Chat)
# ══════════════════════════════════════════════

COUNCIL_CHAT_ID = -5230527343


def _get_telegram_bot_token() -> str:
    """Read bot token from macOS Keychain."""
    result = subprocess.run(
        ["security", "find-generic-password", "-a", "genesis", "-s", "TELEGRAM_BOT_TOKEN", "-w"],
        capture_output=True, text=True, timeout=5,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Failed to read TELEGRAM_BOT_TOKEN from Keychain: {result.stderr.strip()}")
    return result.stdout.strip()


def _determine_from_agent(message: dict) -> str:
    """Determine which agent sent a Telegram group message."""
    from_user = message.get("from", {})
    text = message.get("text", "") or ""

    # Non-bot senders are the Founder
    if not from_user.get("is_bot", False):
        return "founder"

    # Bot messages — identify by prefix tag
    if text.startswith("[Chat]"):
        return "chat"
    if text.startswith("[PM]"):
        return "pm"
    if text.startswith("[Analyst]"):
        return "analyst"
    if text.startswith("[Build]") or text.startswith("[Builder]"):
        return "build"

    return "unknown"


def _send_founder_dm(text: str):
    """Send a DM to the Founder (chat_id 7648927766) for routing errors/mismatches."""
    try:
        token = _get_telegram_bot_token()
        payload = json.dumps({"chat_id": 7648927766, "text": text}).encode("utf-8")
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            result = json.loads(resp.read().decode("utf-8"))
        logger.info(f"[webhook/telegram] Founder DM sent: {text[:80]}")
        return result
    except Exception as e:
        logger.warning(f"[webhook/telegram] Founder DM failed: {e}")


# ── tmux session map for Council routing ──
_COUNCIL_ROLE_TMUX_MAP = {
    "chat": "genesis-chat",
    "pm": "genesis-pm",
    "analyst": "genesis-analyst",
    "build": "genesis-build",
    "builder": "genesis-build",
}


def _route_council_message_to_tmux(from_agent: str, text: str, from_name: str):
    """Route a Council group message to the correct tmux session.

    Routing rules:
    1. Founder message → genesis-pm (PM picks up and starts scope analysis)
    2. PM message with analyst verification request → genesis-analyst
    3. PM message with builder dispatch → genesis-build
    4. Builder completion report → genesis-pm
    5. Unknown/error → Founder DM (7648927766)
    """
    target_session = None
    wake_text = None
    text_lower = text.lower()

    if from_agent == "founder":
        # Rule 1: Founder → PM
        target_session = "genesis-pm"
        wake_text = f"Council Telegram 새 메시지 from Founder: {text[:120]}\n8200 council messages 확인하고 scope 정리 시작."

    elif from_agent == "pm":
        # Rule 2: PM → Analyst (analyst verification request)
        analyst_keywords = ["analyst", "검증", "verify", "분석", "analysis", "확인 요청", "검토"]
        if any(kw in text_lower for kw in analyst_keywords):
            target_session = "genesis-analyst"
            wake_text = f"PM이 검증 요청: {text[:120]}\n8200 council messages 확인하고 분석/검증 수행."
        else:
            # Rule 3: PM → Builder (builder dispatch)
            builder_keywords = ["dispatch", "build", "builder", "빌드", "구현", "작성", "만들어", "implement"]
            if any(kw in text_lower for kw in builder_keywords):
                target_session = "genesis-build"
                wake_text = f"PM이 빌드 dispatch: {text[:120]}\n8200 council messages 확인하고 빌드 시작."
            else:
                # PM message without clear routing — notify PM session for awareness
                target_session = "genesis-pm"
                wake_text = f"PM 메시지 수신 (자기 메시지 FYI): {text[:80]}"

    elif from_agent in ("build", "builder"):
        # Rule 4: Builder completion → PM
        completion_keywords = ["done", "완료", "complete", "finished", "finish", "결과", "빌드완료", "done.", "done!"]
        if any(kw in text_lower for kw in completion_keywords):
            target_session = "genesis-pm"
            wake_text = f"Builder 완료 보고: {text[:120]}\n8200 council messages 확인하고 결과 검토."
        else:
            target_session = "genesis-pm"
            wake_text = f"Builder 메시지: {text[:120]}\n8200 council messages 확인."

    elif from_agent == "analyst":
        # Analyst results go back to PM
        target_session = "genesis-pm"
        wake_text = f"Analyst 검증 결과: {text[:120]}\n8200 council messages 확인."

    else:
        # Rule 5: Unknown/error → Founder DM
        logger.warning(f"[webhook/telegram] Unroutable message from_agent={from_agent}, text={text[:80]}")
        _send_founder_dm(
            f"⚠️ Council 라우팅 불일치\n"
            f"from_agent={from_agent} ({from_name})\n"
            f"text={text[:120]}\n"
            f"대상 tmux 세션을 결정할 수 없습니다."
        )
        return

    # Send to target tmux session
    try:
        safe_wake = wake_text.replace("'", "'\\''")
        result = subprocess.run(
            f"tmux send-keys -t {target_session} '{safe_wake}' Enter",
            shell=True, capture_output=True, timeout=5,
        )
        if result.returncode != 0:
            raise RuntimeError(f"tmux returned {result.returncode}: {result.stderr.decode().strip()}")
        logger.info(f"[webhook/telegram] Routed from_agent={from_agent} → tmux:{target_session}")
    except Exception as e:
        logger.warning(f"[webhook/telegram] tmux route failed ({target_session}): {e}")
        # Rule 5: routing failure → Founder DM
        _send_founder_dm(
            f"⚠️ Council tmux 라우팅 실패\n"
            f"from_agent={from_agent} → target={target_session}\n"
            f"error={e}\n"
            f"text={text[:100]}"
        )


def _forward_dm_to_chat(text: str, from_name: str, chat_id: int, message_id: int, timestamp: str):
    """Forward a DM to Chat's tmux session using <channel> tag format (Telegram plugin compatible)."""
    safe_text = text.replace("'", "'\\''")
    safe_name = from_name.replace("'", "'\\''")
    channel_tag = f'<channel source="telegram" chat_id="{chat_id}" message_id="{message_id}" user="{safe_name}" ts="{timestamp}">{safe_text}</channel>'
    tmux_cmd = f"tmux send-keys -t genesis-chat '{channel_tag}' Enter"
    try:
        subprocess.run(tmux_cmd, shell=True, timeout=5)
        logger.info(f"[webhook/telegram] DM forwarded to Chat tmux (from={from_name}, chat_id={chat_id})")
    except Exception as e:
        logger.warning(f"[webhook/telegram] DM forward failed: {e}")


def _notify_agents_new_message(from_agent: str, text_preview: str):
    """Notify agents via tmux when a new group message arrives from the Founder."""
    preview = text_preview[:100].replace("'", "'\\''")

    tmux_sessions = {
        "genesis-chat": f"Council 그룹 새 메시지 from {from_agent}: {preview}. 8200 council messages 확인해.",
    }

    for session, msg in tmux_sessions.items():
        try:
            safe_msg = msg.replace("'", "'\\''")
            subprocess.run(f"tmux send-keys -t {session} '{safe_msg}' Enter", shell=True, timeout=5)
            logger.info(f"[webhook/telegram] Notified {session}")
        except Exception as e:
            logger.warning(f"[webhook/telegram] Notify {session} failed: {e}")


@app.post("/webhook/telegram")
async def webhook_telegram(update: dict):
    """Receive Telegram webhook updates for the council group chat."""
    message = update.get("message")
    if not message:
        # Could be an edited_message, callback_query, etc. — ignore silently.
        return {"ok": True}

    text = message.get("text", "") or ""
    from_user = message.get("from", {})
    chat = message.get("chat", {})
    chat_id = chat.get("id")
    message_id = message.get("message_id")
    date = message.get("date", 0)
    from_is_bot = from_user.get("is_bot", False)
    from_name = f"{from_user.get('first_name', '')} {from_user.get('last_name', '')}".strip() or str(from_user.get("id", "unknown"))
    timestamp = datetime.fromtimestamp(date, tz=timezone.utc).isoformat() if date else datetime.now(timezone.utc).isoformat()

    # ── Webhook dedup: skip if we already processed this message_id ──
    dedup_key = f"{chat_id}:{message_id}"
    with _processed_telegram_lock:
        if dedup_key in _processed_telegram_msgs:
            logger.info(f"[webhook/telegram] Duplicate message_id={message_id} — skipped")
            return {"ok": True}
        _processed_telegram_msgs.add(dedup_key)
        if len(_processed_telegram_msgs) > 1000:
            _processed_telegram_msgs.clear()

    # Store raw message for debugging
    with _council_lock:
        conn = sqlite3.connect(str(COUNCIL_DB_PATH))
        conn.execute(
            "INSERT INTO telegram_group_messages (telegram_message_id, chat_id, from_user, from_is_bot, text, timestamp, processed) "
            "VALUES (?, ?, ?, ?, ?, ?, 0)",
            (message_id, chat_id, from_name, int(from_is_bot), text, timestamp),
        )
        conn.commit()
        conn.close()

    # Bot filter: block Chat/consultant bots (loop prevention), but route PM/Analyst/Builder
    if from_is_bot:
        council_agent_prefixes = ("[PM]", "[Analyst]", "[Builder]", "[Build]", "[Chat]")
        if not any(text.startswith(p) for p in council_agent_prefixes):
            logger.info(f"[webhook/telegram] Bot message stored (from={from_name}, msg_id={message_id}) — not re-distributed")
            return {"ok": True}

    # Route by chat type: DM vs group
    chat_type = chat.get("type", "private")  # "private", "group", "supergroup"

    if chat_type == "private":
        # DM message — route through intelligence_chat directly (no HTTP self-call)
        try:
            result = await intelligence_chat(
                IntelligenceChatIn(
                    message=text,
                    chat_id=str(chat_id),
                    user=from_name,
                    message_id=str(message_id),
                )
            )
            reply_text = result.get("reply", "")
            if reply_text:
                _send_telegram_reply(chat_id, reply_text)
                logger.info(f"[webhook/telegram] DM answered via intelligence — from={from_name}, chat_id={chat_id}")
            return {"ok": True}
        except Exception as e:
            logger.warning(f"[webhook/telegram] intelligence_chat failed: {e}, falling back to tmux")
        # Fallback: forward to Chat tmux
        _forward_dm_to_chat(text, from_name, chat_id, message_id, timestamp)
        logger.info(f"[webhook/telegram] DM routed to Chat (fallback) — from={from_name}, chat_id={chat_id}, msg_id={message_id}")
        return {"ok": True}

    # Group message — existing logic: determine agent, store in council_messages
    from_agent = _determine_from_agent(message)

    # Store in council_messages for all agents to read
    now = datetime.now(timezone.utc).isoformat()
    with _council_lock:
        conn = sqlite3.connect(str(COUNCIL_DB_PATH))
        conn.execute(
            "INSERT INTO council_messages (from_agent, to_agent, type, content, requires_all, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (from_agent, "all", "telegram_group", text, 0, now),
        )
        conn.commit()
        conn.close()

    logger.info(f"[webhook/telegram] Message distributed — from={from_agent} ({from_name}), chat_id={chat_id}, msg_id={message_id}")

    # Route to correct tmux session based on from_agent and message content
    _route_council_message_to_tmux(from_agent, text, from_name)

    return {"ok": True}


@app.post("/api/council/telegram/register-webhook")
async def register_telegram_webhook():
    """Register the Telegram webhook with the Bot API."""
    try:
        token = _get_telegram_bot_token()
    except Exception as e:
        raise HTTPException(500, f"Could not read bot token: {e}")

    webhook_url = "https://kyuwons-mac-mini.tailfe2393.ts.net/webhook/telegram"
    api_url = f"https://api.telegram.org/bot{token}/setWebhook"

    payload = json.dumps({"url": webhook_url}).encode("utf-8")
    req = urllib.request.Request(api_url, data=payload, headers={"Content-Type": "application/json"}, method="POST")

    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            result = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        raise HTTPException(502, f"Telegram API error: {e}")

    logger.info(f"[webhook/telegram] Webhook registered: {result}")
    return result


@app.get("/api/council/telegram/webhook-status")
async def telegram_webhook_status():
    """Get current Telegram webhook status."""
    try:
        token = _get_telegram_bot_token()
    except Exception as e:
        raise HTTPException(500, f"Could not read bot token: {e}")

    api_url = f"https://api.telegram.org/bot{token}/getWebhookInfo"

    req = urllib.request.Request(api_url, method="GET")

    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            result = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        raise HTTPException(502, f"Telegram API error: {e}")

    return result


# ══════════════════════════════════════════════
#  Daemon Loop — Proactive monitoring & scheduled reports
# ══════════════════════════════════════════════

_DAEMON_INTERVAL = 60  # check every 60 seconds
_STATUS_CHECK_INTERVAL = 1800  # 30 minutes
_last_status_check = 0.0
_WEBHOOK_CHECK_INTERVAL = 300  # 5 minutes — re-register if cleared by MCP plugin
_last_webhook_check = 0.0

DAEMON_HISTORY_PATH = STATE / "daemon_history.md"


def _log_daemon_event(event_type: str, summary: str):
    """Append a daemon event to state/daemon_history.md for audit trail."""
    try:
        now_utc = datetime.now(timezone.utc)
        ET = ZoneInfo("America/New_York")
        now_et = now_utc.astimezone(ET)
        timestamp_et = now_et.strftime("%Y-%m-%d %H:%M ET")

        line = f"- [{timestamp_et}] [{event_type}] {summary}\n"

        # Create file with header if it doesn't exist
        if not DAEMON_HISTORY_PATH.exists():
            DAEMON_HISTORY_PATH.write_text(
                "# Genesis Daemon History\n"
                "Append-only log of daemon events: status checks, reports, alerts.\n\n"
            )

        with open(DAEMON_HISTORY_PATH, "a", encoding="utf-8") as f:
            f.write(line)
    except Exception as e:
        logger.warning(f"[daemon] history.md log failed: {e}")


def _check_stuck_tasks() -> list:
    """Find tasks stuck in dispatched/in_progress for >10 minutes."""
    stuck = []
    try:
        tasks = _read_tasks()
        now = datetime.now(timezone.utc)
        for t in tasks:
            if t.get("status") in ("dispatched", "in_progress"):
                created = t.get("created", "")
                if created:
                    try:
                        task_time = datetime.fromisoformat(created.replace("Z", "+00:00"))
                        age_min = (now - task_time).total_seconds() / 60
                        if age_min > 30:
                            stuck.append(f"- {t.get('task_id')}: {t.get('status')} ({int(age_min)}분 경과) — {t.get('description', '')[:80]}")
                    except Exception:
                        pass
    except Exception:
        pass
    return stuck


def _build_daily_todo() -> str:
    """Build a 'today's tasks' summary from active tasks + awareness."""
    lines = ["오늘 할 일:"]
    try:
        tasks = _read_tasks()
        active = [t for t in tasks if t.get("status") in ("created", "dispatched", "in_progress")]
        if active:
            for t in active[:10]:
                lines.append(f"- [{t.get('status')}] {t.get('description', '')[:100]}")
        else:
            lines.append("- 활성 task 없음")
    except Exception:
        lines.append("- tasks.json 읽기 실패")

    # Add awareness summary
    awareness_path = STATE / "awareness.md"
    if awareness_path.exists():
        try:
            content = awareness_path.read_text()[:500]
            lines.append(f"\n시스템 상태 (awareness.md):\n{content}")
        except Exception:
            pass

    return "\n".join(lines)


def _build_daily_summary() -> str:
    """Build end-of-day summary from completed tasks + worker history."""
    lines = ["오늘 요약:"]
    try:
        tasks = _read_tasks()
        done_today = []
        today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        for t in tasks:
            rt = t.get("result_time", "") or t.get("created", "")
            if today_str in rt and t.get("status") in ("done", "verified"):
                done_today.append(t)
        if done_today:
            lines.append(f"완료: {len(done_today)}개")
            for t in done_today[:10]:
                lines.append(f"- ✅ {t.get('description', '')[:100]}")
        else:
            lines.append("- 오늘 완료된 task 없음")

        failed = [t for t in tasks if today_str in (t.get("result_time", "") or t.get("created", ""))
                  and t.get("status") in ("failed", "timeout")]
        if failed:
            lines.append(f"\n실패: {len(failed)}개")
            for t in failed[:5]:
                lines.append(f"- ❌ {t.get('description', '')[:100]}")

        still_active = [t for t in tasks if t.get("status") in ("dispatched", "in_progress")]
        if still_active:
            lines.append(f"\n아직 진행 중: {len(still_active)}개")
    except Exception:
        lines.append("- tasks.json 읽기 실패")

    return "\n".join(lines)


def _check_standing_goals():
    """Check standing goals and dispatch any that are due."""
    goals_path = BRAIN_DIR / "standing_goals.json"
    if not goals_path.exists():
        return
    try:
        goals = json.loads(goals_path.read_text())
        now = datetime.now(timezone.utc)
        changed = False
        for goal in goals:
            if not goal.get("enabled", True):
                continue
            next_due = goal.get("next_due")
            if not next_due:
                continue
            try:
                due_time = datetime.fromisoformat(next_due.replace("Z", "+00:00"))
            except Exception:
                continue
            if now >= due_time:
                # Dispatch this goal
                task_id = _gen_task_id()
                desc = goal.get("description", "")
                with _tasks_lock:
                    tasks = _read_tasks()
                    tasks.append({
                        "task_id": task_id,
                        "created": now.isoformat(),
                        "status": "dispatched",
                        "assigned_to": "claude-worker",
                        "description": desc,
                        "expected_output": "",
                        "verification": "",
                        "result": None,
                        "result_time": None,
                        "verified": False,
                        "standing_goal": goal["goal_id"],
                    })
                    _write_tasks(tasks)
                prompt = _build_worker_prompt(task_id, desc, "", "")
                import asyncio as _aio
                _aio.create_task(_spawn_worker_with_notify(task_id, prompt, 300, description=desc, notify_chat_id="7648927766"))
                logger.info(f"[daemon] Standing goal {goal['goal_id']} dispatched as {task_id}")
                _log_daemon_event("STANDING_GOAL", f"{goal['goal_id']} dispatched as {task_id}: {desc[:60]}")
                _send_founder_dm(f"\U0001f527 Standing goal [{goal['goal_id']}] dispatched: {desc[:80]}")
                # Update timestamps
                goal["last_executed"] = now.isoformat()
                freq = goal.get("frequency", "daily")
                if freq == "daily":
                    from datetime import timedelta
                    goal["next_due"] = (now + timedelta(days=1)).isoformat()
                elif freq == "weekly":
                    from datetime import timedelta
                    goal["next_due"] = (now + timedelta(weeks=1)).isoformat()
                elif freq == "monthly":
                    from datetime import timedelta
                    goal["next_due"] = (now + timedelta(days=30)).isoformat()
                changed = True
        if changed:
            goals_path.write_text(json.dumps(goals, indent=2))
    except Exception as e:
        logger.warning(f"[daemon] Standing goals check failed: {e}")


async def _daemon_loop():
    """Background daemon: status checks every 30min, daily reports at 8am/11pm ET."""
    global _last_status_check, _last_webhook_check
    logger.info("[daemon] Daemon loop started")

    ET = ZoneInfo("America/New_York")

    _morning_sent_today = None
    _evening_sent_today = None

    while True:
        try:
            await asyncio.sleep(_DAEMON_INTERVAL)
            now_utc = datetime.now(timezone.utc)
            now_et = now_utc.astimezone(ET)
            today_date = now_et.strftime("%Y-%m-%d")

            # ── 5-minute webhook health check ──
            # Only re-register when MCP plugin is NOT polling (avoid 409 fight)
            if (now_utc.timestamp() - _last_webhook_check) >= _WEBHOOK_CHECK_INTERVAL:
                _last_webhook_check = now_utc.timestamp()
                try:
                    # Check if bun/Telegram MCP plugin is actively running
                    mcp_running = subprocess.run(
                        ["pgrep", "-f", "external_plugins/telegram"],
                        capture_output=True,
                    ).returncode == 0
                    if mcp_running:
                        logger.debug("[daemon] Webhook check skipped — MCP plugin polling")
                    else:
                        token = _get_telegram_bot_token()
                        req = urllib.request.Request(
                            f"https://api.telegram.org/bot{token}/getWebhookInfo",
                            method="GET",
                        )
                        with urllib.request.urlopen(req, timeout=10) as resp:
                            info = json.loads(resp.read().decode("utf-8"))
                        current_url = info.get("result", {}).get("url", "")
                        expected_url = "https://kyuwons-mac-mini.tailfe2393.ts.net/webhook/telegram"
                        if current_url != expected_url:
                            await register_telegram_webhook()
                            logger.info(f"[daemon] Webhook restored (was: '{current_url}')")
                            _log_daemon_event("WEBHOOK_RESTORED", f"Webhook was '{current_url}' — re-registered")
                        else:
                            logger.debug("[daemon] Webhook OK")
                except Exception as e:
                    logger.warning(f"[daemon] Webhook health check failed: {e}")

            # ── 30-minute status check ──
            if (now_utc.timestamp() - _last_status_check) >= _STATUS_CHECK_INTERVAL:
                _last_status_check = now_utc.timestamp()
                stuck = _check_stuck_tasks()
                if stuck:
                    msg = f"⚠️ 상태 체크 ({now_et.strftime('%H:%M')} ET)\n\n막힌 task:\n" + "\n".join(stuck)
                    _send_founder_dm(msg)
                    logger.info(f"[daemon] Stuck tasks alert sent: {len(stuck)} tasks")
                    _log_daemon_event("STATUS_CHECK", f"막힌 task {len(stuck)}개 — DM 알림 전송: {'; '.join(stuck[:3])}")
                else:
                    logger.info(f"[daemon] Status check — no stuck tasks")
                    _log_daemon_event("STATUS_CHECK", "이상 없음 — 막힌 task 없음")

                # Check standing goals during each status check
                _check_standing_goals()

                # Re-register Telegram webhook (prevents Telegram from disabling it after errors)
                try:
                    await register_telegram_webhook()
                except Exception as e:
                    logger.warning(f"[daemon] Webhook re-registration failed: {e}")

            # ── Morning report 8:00 ET ──
            if now_et.hour == 8 and 0 <= now_et.minute < 2 and _morning_sent_today != today_date:
                _morning_sent_today = today_date
                report = _build_daily_todo()
                _send_founder_dm(f"☀️ Genesis 아침 보고 ({today_date})\n\n{report}")
                logger.info(f"[daemon] Morning report sent")
                _log_daemon_event("MORNING_REPORT", f"아침 보고 전송 — {today_date}")

            # ── Evening report 23:00 ET (with analytics) ──
            if now_et.hour == 23 and 0 <= now_et.minute < 2 and _evening_sent_today != today_date:
                _evening_sent_today = today_date
                report = _build_daily_summary()
                # Run analytics and inject into awareness + evening report
                analytics_section = ""
                if _run_analytics:
                    try:
                        metrics = _run_analytics(hours=24)
                        if _inject_awareness:
                            _inject_awareness(metrics)
                        if _format_metrics:
                            analytics_section = "\n\n" + _format_metrics(metrics)
                        logger.info("[daemon] Analytics batch completed")
                    except Exception as ae:
                        logger.warning(f"[daemon] Analytics failed: {ae}")
                _send_founder_dm(f"🌙 Genesis 저녁 보고 ({today_date})\n\n{report}{analytics_section}")
                logger.info(f"[daemon] Evening report sent")
                _log_daemon_event("EVENING_REPORT", f"저녁 보고 전송 — {today_date}")

        except Exception as e:
            logger.warning(f"[daemon] Loop error: {e}")


# ── Startup ──

@app.on_event("startup")
async def on_startup():
    logger.info(f"Genesis AI OS v2 online — port {PORT}")
    if unified_stream:
        unified_stream.write("os", "started", f"Genesis AI OS v2 online on port {PORT}")
    _log_daemon_event("STARTUP", f"Genesis AI OS v2 시작 — port {PORT}")
    if _events:
        _events.emit("system.startup", source="8200", actor="genesis",
                     payload={"port": PORT, "modules": {"memory": genesis_mem is not None, "events": True}})
    asyncio.create_task(_daemon_loop())
    # Auto-register Telegram webhook on every startup
    try:
        await register_telegram_webhook()
        logger.info("[startup] Telegram webhook auto-registered")
    except Exception as e:
        logger.warning(f"[startup] Telegram webhook registration failed: {e}")
