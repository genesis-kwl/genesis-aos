#!/usr/bin/env python3
"""
Genesis Core AOS — The Brain
A persistent FastAPI service on localhost:7100.

Genesis OS is the Brain — the central intelligence service that:
  - Receives messages from any surface (Channel, Telegram, CLI)
  - Manages ONE persistent Claude subprocess shared across all surfaces
  - Streams think-mode responses via SSE
  - Dispatches build-mode work to the worker pool
  - Provides infrastructure: memory, stream, awareness, receipts, chronicle

Endpoints:
    POST /message           — Send a message, get ack + mode + stream_url
    GET  /stream/{id}       — SSE streaming for think mode
    GET  /dispatch/{id}     — Poll worker status for build mode
    GET  /health            — Service health
    GET  /workers           — Live worker status
    GET  /workers/ui        — Workers dashboard HTML
    GET  /status            — System status
    GET  /receipts          — Dispatch receipts
    GET  /stream            — Recent stream events (legacy)
    GET  /awareness         — Current awareness text
    GET  /memory/*          — Memory endpoints
    GET  /chronicle/*       — Chronicle endpoints
    GET  /contractors/*     — Contractor endpoints
    GET  /recall            — Memory recall search
    POST /dispatch/hand     — Direct CLI dispatch
    POST /dispatch/task     — Queue a task
    POST /cross-pillar      — Cross-pillar communication
    POST /pillar-status     — Pillar status push
    POST /log               — Log an event
    POST /chronicle         — Capture chronicle entry
    POST /stream            — Write to stream (legacy)
    POST /contractors/*     — Contractor management
    POST /api/conversation  — Write to cross-surface conversation store

Run:
    uvicorn core.genesis_os:app --host 127.0.0.1 --port 7100
"""

import asyncio
import json
import logging
import os
import re
import subprocess
import sys
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse, parse_qs

# Remove core/ from sys.path before FastAPI import to prevent
# core/secrets.py from shadowing Python's stdlib secrets module.
_core_dir = str(Path(__file__).parent)
if _core_dir in sys.path:
    sys.path.remove(_core_dir)

from fastapi import FastAPI, HTTPException, Request, Query
from fastapi.responses import JSONResponse, HTMLResponse, PlainTextResponse
from starlette.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

# ── Paths ──
ROOT = Path.home() / "AI"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "core"))

# ── Logging ──
LOG_DIR = ROOT / "logs" / "os_dispatch"
LOG_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s — %(message)s",
    handlers=[
        logging.FileHandler(ROOT / "logs" / "genesis_os.log"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("genesis.os")

# ── Machine Lock ──
from core.machine_lock import verify_machine
verify_machine()

# ── Paths ──
HANDOFF_DIR = ROOT / "handoffs" / "os"
TASK_QUEUE_PATH = ROOT / "task_queue.json"
WORKER_STATUS_PATH = ROOT / "state" / "worker_status.json"
DISPATCH_RESULTS_DIR = ROOT / "state" / "dispatch_results"
RECEIPTS_PATH = ROOT / "state" / "receipts.json"
IDENTITY_PATH = ROOT / "state" / "genesis_identity.txt"
CONVO_IDENTITY_PATH = ROOT / "conversational_identity.md"
ENV_PATH = ROOT / ".env"

PORT = 7100

# ── Ollama Config (offline fallback only — not actively used) ──
OLLAMA_URL = "http://localhost:11434"
OLLAMA_FALLBACK_MODEL = "mistral:latest"


# ══════════════════════════════════════════════
#  Module Imports (graceful fallback)
# ══════════════════════════════════════════════

# Unified Stream
try:
    from core.genesis_stream import stream as unified_stream
except ImportError:
    try:
        from genesis_stream import stream as unified_stream
    except ImportError:
        class _NoOpStream:
            def write(self, *a, **kw): return {}
            def recent(self, *a, **kw): return []
            def awareness(self, *a, **kw): return ""
            def trim(self, *a, **kw): pass
        unified_stream = _NoOpStream()

# Genesis Memory (SQLite + FTS5)
try:
    from core.genesis_memory import mem as genesis_mem
except ImportError:
    try:
        from genesis_memory import mem as genesis_mem
    except ImportError:
        genesis_mem = None

# Memory Recall
try:
    from core.memory_recall import recall as memory_recall_fn
except Exception:
    try:
        from memory_recall import recall as memory_recall_fn
    except Exception:
        memory_recall_fn = None

# Conversation Store
try:
    from core.conversation_store import convo
except Exception as e:
    logger.warning(f"conversation_store unavailable: {e}")
    convo = None

# Session Context
try:
    from core.session_context import session_context
except Exception as e:
    logger.warning(f"session_context unavailable: {e}")
    session_context = None

# Worker Pool
try:
    from core.worker_pool import WorkerPool, sanitize_output
except Exception as e:
    logger.warning(f"worker_pool unavailable: {e}")
    WorkerPool = None
    sanitize_output = lambda x: x

# Context Builder
try:
    from core.context_builder import build_worker_context
except Exception as e:
    logger.warning(f"context_builder unavailable: {e}")
    build_worker_context = None

# Chronicle
try:
    from core.genesis_chronicle import chronicle
except ImportError:
    try:
        from genesis_chronicle import chronicle
    except ImportError:
        chronicle = None

# Contractor Manager (archived — deferred)
contractor_mgr = None


# ══════════════════════════════════════════════
#  Identity
# ══════════════════════════════════════════════

def load_identity():
    """Load the canonical Genesis identity block."""
    try:
        if IDENTITY_PATH.exists():
            return IDENTITY_PATH.read_text().strip()
    except Exception:
        pass
    return "You are Genesis — the intelligence of Genesis Core AOS, powered by Claude Opus."


def load_system_prompt():
    """Load the conversational identity as system prompt for PersistentClaude."""
    try:
        if CONVO_IDENTITY_PATH.exists():
            return CONVO_IDENTITY_PATH.read_text().strip()
    except Exception:
        pass
    return load_identity()


# ══════════════════════════════════════════════
#  Receipts
# ══════════════════════════════════════════════

_receipts = []
_MAX_RECEIPTS = 100


def load_receipts():
    global _receipts
    try:
        if RECEIPTS_PATH.exists():
            _receipts = json.loads(RECEIPTS_PATH.read_text())
    except Exception:
        _receipts = []


def save_receipts():
    try:
        RECEIPTS_PATH.parent.mkdir(parents=True, exist_ok=True)
        RECEIPTS_PATH.write_text(json.dumps(_receipts, indent=2))
    except Exception:
        pass


def add_receipt(dispatch_id, source, target, task_summary, status="dispatched"):
    receipt = {
        "id": dispatch_id,
        "source": source,
        "target": target,
        "task": task_summary[:200],
        "status": status,
        "created_at": datetime.now().isoformat(),
        "updated_at": datetime.now().isoformat(),
        "history": [
            {"status": status, "at": datetime.now().isoformat()}
        ],
    }
    _receipts.insert(0, receipt)
    if len(_receipts) > _MAX_RECEIPTS:
        _receipts.pop()
    save_receipts()
    return receipt


def update_receipt(dispatch_id, status):
    for r in _receipts:
        if r["id"] == dispatch_id:
            r["status"] = status
            r["updated_at"] = datetime.now().isoformat()
            r["history"].append({"status": status, "at": datetime.now().isoformat()})
            save_receipts()
            return r
    return None


def get_receipts(limit=20):
    return _receipts[:limit]


def get_receipt(dispatch_id):
    for r in _receipts:
        if r["id"] == dispatch_id:
            return r
    return None


# ══════════════════════════════════════════════
#  Console Colors
# ══════════════════════════════════════════════

DIM = "\033[2m"
RESET = "\033[0m"
BOLD = "\033[1m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[31m"
BLUE = "\033[34m"


# ══════════════════════════════════════════════
#  Infrastructure Helpers
# ══════════════════════════════════════════════

def ensure_dirs():
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    HANDOFF_DIR.mkdir(parents=True, exist_ok=True)
    RECEIPTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    DISPATCH_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (ROOT / "tmp").mkdir(parents=True, exist_ok=True)


def find_claude():
    """Find the claude CLI binary."""
    home = str(Path.home())
    paths = [
        "/usr/local/bin/claude",
        "/opt/homebrew/bin/claude",
        f"{home}/.npm-global/bin/claude",
        f"{home}/.local/bin/claude",
    ]
    for p in paths:
        if Path(p).exists():
            return p
    try:
        result = subprocess.run(
            ["which", "claude"], capture_output=True, text=True, timeout=5
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
    except Exception:
        pass
    return None


def log_event(event_type, data):
    """Log an OS event to disk."""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = LOG_DIR / f"{event_type}_{ts}_{uuid.uuid4().hex[:6]}.json"
    entry = {
        "type": event_type,
        "timestamp": datetime.now().isoformat(),
        **data,
    }
    try:
        log_file.write_text(json.dumps(entry, indent=2))
    except Exception:
        pass
    return entry


# ══════════════════════════════════════════════
#  dispatch_to_hand — Legacy CLI dispatch (sync, blocking)
# ══════════════════════════════════════════════

def dispatch_to_hand(task, timeout=600):
    """Dispatch a task to Genesis (Claude Code CLI) and return the result."""
    claude_bin = find_claude()
    if not claude_bin:
        return {"status": "error", "message": "Claude CLI not found."}

    dispatch_id = f"os_{uuid.uuid4().hex[:8]}"
    log_event("dispatch", {
        "dispatch_id": dispatch_id,
        "task": task[:500],
        "status": "dispatched",
    })
    add_receipt(dispatch_id, "genesis", "genesis", task, "dispatched")

    unified_stream.write("os", "dispatch",
        f"OS → Genesis: {task[:120]}",
        meta={"dispatch_id": dispatch_id, "target": "genesis", "source": "os"})

    logger.info(f"[OS → Genesis] {task[:80]}...")
    update_receipt(dispatch_id, "processing")

    try:
        result = subprocess.run(
            [claude_bin, "-p", task, "--dangerously-skip-permissions", "--output-format", "text"],
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=str(ROOT),
        )

        output = result.stdout.strip()
        status = "completed" if result.returncode == 0 else "failed"

        if result.stderr:
            stderr_clean = result.stderr.strip()
            if stderr_clean:
                log_event("dispatch_stderr", {
                    "dispatch_id": dispatch_id,
                    "stderr": stderr_clean[:1000],
                })

        log_event("dispatch_response", {
            "dispatch_id": dispatch_id,
            "exit_code": result.returncode,
            "response_length": len(output),
            "status": status,
        })
        update_receipt(dispatch_id, status)

        logger.info(f"[Genesis → OS] Done ({len(output)} chars)")

        unified_stream.write("genesis", status,
            f"{task[:120]}",
            meta={"dispatch_id": dispatch_id, "output_len": len(output)})

        if len(output) > 15000:
            output = output[:15000] + "\n... [truncated]"

        return {
            "status": status,
            "dispatch_id": dispatch_id,
            "output": output or "(no output)",
            "exit_code": result.returncode,
        }

    except subprocess.TimeoutExpired:
        recent = unified_stream.recent(10, source_filter="genesis")
        finished = any(
            e.get("action") == "session_end" and e.get("meta", {}).get("dispatch_id") == dispatch_id
            for e in recent
        ) if recent else False
        if not finished and recent:
            finished = any(
                e.get("action") == "session_end"
                and e.get("t", "") > (datetime.now() - timedelta(seconds=30)).isoformat()
                for e in recent
            )

        if finished:
            log_event("late_completion", {"dispatch_id": dispatch_id})
            update_receipt(dispatch_id, "completed")
            unified_stream.write("genesis", "completed",
                f"{task[:120]}",
                meta={"dispatch_id": dispatch_id, "note": "completed at timeout boundary"})
            return {"status": "completed", "dispatch_id": dispatch_id, "output": "(completed — output written to stream)", "note": "finished at timeout boundary"}
        else:
            log_event("dispatch_timeout", {"dispatch_id": dispatch_id})
            update_receipt(dispatch_id, "timeout")
            task_short = task[:80]
            unified_stream.write("genesis", "timeout",
                f"Needed more time: {task_short}",
                meta={"dispatch_id": dispatch_id, "timeout_seconds": timeout})
            return {"status": "timeout", "dispatch_id": dispatch_id, "message": f"Task needed more time ({timeout}s limit). Consider breaking it down.", "task_summary": task_short}
    except Exception as e:
        log_event("dispatch_error", {"dispatch_id": dispatch_id, "error": str(e)})
        update_receipt(dispatch_id, "error")
        unified_stream.write("genesis", "error",
            f"Error: {task[:120]}",
            meta={"dispatch_id": dispatch_id, "error": str(e)[:200]})
        return {"status": "error", "dispatch_id": dispatch_id, "message": str(e)}


# ══════════════════════════════════════════════
#  Worker Status (file-based, for legacy /workers)
# ══════════════════════════════════════════════

def get_worker_status():
    """Get current worker status from worker_status.json, active claude processes, and dispatch results."""
    workers = []
    now = datetime.now()

    registered = {}
    try:
        if WORKER_STATUS_PATH.exists():
            data = json.loads(WORKER_STATUS_PATH.read_text())
            for w in data.get("workers", []):
                registered[w.get("id", "")] = w
    except Exception:
        pass

    active_pids = set()
    try:
        result = subprocess.run(
            ["ps", "aux"], capture_output=True, text=True, timeout=5
        )
        for line in result.stdout.split("\n"):
            if "claude" in line and "-p" in line and "grep" not in line:
                parts = line.split()
                if len(parts) >= 2:
                    active_pids.add(parts[1])
    except Exception:
        pass

    completed_ids = set()
    try:
        if DISPATCH_RESULTS_DIR.exists():
            for f in sorted(DISPATCH_RESULTS_DIR.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True)[:50]:
                if f.suffix == ".json":
                    try:
                        d = json.loads(f.read_text())
                        did = d.get("dispatch_id", "")
                        if did:
                            completed_ids.add(did)
                    except Exception:
                        pass
    except Exception:
        pass

    for wid, w in registered.items():
        status = w.get("status", "running")
        started = w.get("start_time", "")
        est_duration = w.get("estimated_duration_seconds", 300)
        explicit_progress = w.get("progress_percent")

        elapsed = 0
        if started:
            try:
                start_dt = datetime.fromisoformat(started)
                elapsed = (now - start_dt).total_seconds()
            except Exception:
                pass

        if wid in completed_ids and status == "running":
            status = "done"

        if status == "done":
            progress = 100
        elif status == "failed":
            progress = explicit_progress if explicit_progress is not None else 0
        elif explicit_progress is not None:
            progress = min(95, explicit_progress)
        elif est_duration > 0 and elapsed > 0:
            progress = min(95, int((elapsed / est_duration) * 100))
        else:
            progress = 0

        eta = 0
        if status == "running" and est_duration > 0:
            eta = max(0, est_duration - elapsed)

        workers.append({
            "id": wid,
            "task": w.get("task", ""),
            "status": status,
            "progress": progress,
            "started": started,
            "eta_seconds": round(eta),
            "elapsed_seconds": round(elapsed),
        })

    return {"workers": workers, "timestamp": now.isoformat()}


def get_system_status():
    """Get current system status."""
    status = {"timestamp": datetime.now().isoformat()}

    try:
        result = subprocess.run(
            ["launchctl", "list"], capture_output=True, text=True, timeout=5
        )
        services = {}
        for line in result.stdout.split("\n"):
            if "genesis" in line.lower():
                parts = line.split()
                if len(parts) >= 3:
                    pid = parts[0]
                    label = parts[2]
                    short = label.replace("com.genesis.", "").replace("genesis.", "")
                    services[short] = "running" if pid != "-" else "stopped"
        status["services"] = services
    except Exception:
        status["services"] = {}

    try:
        data = json.loads(TASK_QUEUE_PATH.read_text())
        tasks = data.get("tasks", []) if isinstance(data, dict) else data
        pending = [t for t in tasks if t.get("status") == "pending"]
        status["pending_tasks"] = len(pending)
    except Exception:
        status["pending_tasks"] = 0

    status["os_port"] = PORT
    status["genesis_dir"] = str(ROOT)

    return status


# ══════════════════════════════════════════════
#  Message Classification (rule-based)
# ══════════════════════════════════════════════

_GREETINGS = {"hi", "hey", "hello", "yo", "sup", "morning", "evening", "night",
              "good morning", "good evening", "good night", "gm", "gn"}

_BUILD_PATTERNS = re.compile(
    r'(?:^|\b)(?:build|create|make|deploy|fix|write|implement|set\s*up|install|'
    r'configure|delete|remove|move|archive|refactor|wire|connect|start|stop|restart|'
    r'dispatch|launch|ship|push|commit|merge|scaffold|generate)\b',
    re.IGNORECASE
)

_THINK_PATTERNS = re.compile(
    r'\b(?:what do you think|how do you feel|tell me about|explain|why\b|should I|'
    r'would you|your opinion|your take|walk me through|help me understand|'
    r'what happened|what\'s going on|how does|what does|do you think)\b',
    re.IGNORECASE
)

_CASUAL_RESPONSES = [
    "Hey. What's on your mind?",
    "Morning. What are we working on?",
    "Hey. Ready when you are.",
    "What do you need?",
]


def classify_message(text: str) -> str:
    """Classify a message as casual, think, or build."""
    s = text.strip().lower()
    if s in _GREETINGS:
        return "casual"
    if s.startswith('/'):
        return "build"
    if s.endswith('?'):
        return "think"
    if _THINK_PATTERNS.search(s):
        return "think"
    if _BUILD_PATTERNS.search(s):
        return "build"
    return "think"  # default


# ══════════════════════════════════════════════
#  PersistentClaude — Shared Subprocess
# ══════════════════════════════════════════════

class PersistentClaude:
    """Manages a long-running claude subprocess shared across all surfaces.

    First message starts the process (cold start). Every message after
    is sent to the same process via stdin — no process startup overhead.
    """

    def __init__(self, claude_bin: str, system_prompt: str):
        self.claude_bin = claude_bin
        self.system_prompt = system_prompt
        self.proc: Optional[asyncio.subprocess.Process] = None
        self.session_id: Optional[str] = None
        self._lock = asyncio.Lock()
        self._msg_lock = asyncio.Lock()  # Only one message at a time
        self._reader_buffer = b""
        self._started_at: Optional[datetime] = None

    async def ensure_alive(self) -> bool:
        """Start the subprocess if not running. Returns True if alive."""
        if self.proc and self.proc.returncode is None:
            return True

        async with self._lock:
            # Double-check after acquiring lock
            if self.proc and self.proc.returncode is None:
                return True

            # Write system prompt to temp file to avoid CLI arg length limits (27KB+)
            prompt_file = ROOT / "tmp" / "brain_system_prompt.txt"
            prompt_file.parent.mkdir(parents=True, exist_ok=True)
            prompt_file.write_text(self.system_prompt)

            cmd = [
                self.claude_bin, "-p",
                "--input-format", "stream-json",
                "--output-format", "stream-json",
                "--verbose",
                "--include-partial-messages",
                "--dangerously-skip-permissions",
                "--system-prompt-file", str(prompt_file),
            ]

            try:
                env = {**os.environ, "PYTHONUNBUFFERED": "1"}
                self.proc = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    cwd=str(ROOT),
                    env=env,
                )
                self._started_at = datetime.now()
                self._reader_buffer = b""
                logger.info(
                    f"PersistentClaude started (PID {self.proc.pid})"
                )

                # Read the init event to capture session_id
                try:
                    init_line = await asyncio.wait_for(
                        self.proc.stdout.readline(), timeout=90
                    )
                    if init_line:
                        init_event = json.loads(init_line.decode("utf-8", errors="replace"))
                        if init_event.get("type") == "system":
                            self.session_id = init_event.get("session_id")
                            logger.info(
                                f"PersistentClaude session: {self.session_id}"
                            )
                    else:
                        logger.warning("PersistentClaude empty init line")
                        if self.proc.returncode is not None:
                            stderr = await self.proc.stderr.read()
                            logger.error(f"PersistentClaude died on start (rc={self.proc.returncode}): {stderr.decode()[:500]}")
                            self.proc = None
                            return False
                except asyncio.TimeoutError:
                    logger.warning(f"PersistentClaude init timeout (90s) — rc={self.proc.returncode}")
                    if self.proc.returncode is not None:
                        stderr = await self.proc.stderr.read()
                        logger.error(f"PersistentClaude died during init: {stderr.decode()[:500]}")
                        self.proc = None
                        return False
                except json.JSONDecodeError:
                    logger.warning("PersistentClaude init line not JSON")

                return True

            except Exception as e:
                logger.error(f"Failed to start PersistentClaude: {e}")
                self.proc = None
                return False

    async def send_message(self, text: str):
        """Send a message and yield response events as they arrive.

        Only one message can be in-flight at a time. If another message is
        already being processed, this waits for it to finish first.

        Yields dicts: {'type': 'delta', 'text': '...'} or {'type': 'done', 'text': '...'}
        """
        async with self._msg_lock:
            async for event in self._send_message_inner(text):
                yield event

    async def _send_message_inner(self, text: str):
        """Internal: send message and read response. Must be called under _msg_lock."""
        if not await self.ensure_alive():
            yield {"type": "error", "text": "Failed to start Claude process"}
            return

        # Check if process is actually alive before writing
        if self.proc.returncode is not None:
            logger.warning(f"PersistentClaude process dead (rc={self.proc.returncode}), restarting")
            self.proc = None
            if not await self.ensure_alive():
                yield {"type": "error", "text": "Failed to restart Claude process"}
                return

        # Drain any leftover lines from previous response (rate_limit_event, etc.)
        try:
            while True:
                line = await asyncio.wait_for(self.proc.stdout.readline(), timeout=0.1)
                if not line:
                    break
                # Discard leftover lines
        except asyncio.TimeoutError:
            pass  # No leftover lines — good
        except Exception:
            pass

        # Build the input message
        msg = json.dumps({
            "type": "user",
            "message": {
                "role": "user",
                "content": [{"type": "text", "text": text}],
            },
        })

        try:
            self.proc.stdin.write((msg + "\n").encode("utf-8"))
            await self.proc.stdin.drain()
        except Exception as e:
            logger.error(f"Failed to write to PersistentClaude: {e}")
            await self.kill()
            yield {"type": "error", "text": f"Process write failed: {e}"}
            return

        # Read response events until we get a result
        full_text = ""
        try:
            while True:
                line = await asyncio.wait_for(
                    self.proc.stdout.readline(), timeout=120
                )
                if not line:
                    logger.warning("PersistentClaude stdout closed")
                    await self.kill()
                    break

                line_str = line.decode("utf-8", errors="replace").strip()
                if not line_str:
                    continue

                try:
                    event = json.loads(line_str)
                except json.JSONDecodeError:
                    continue

                event_type = event.get("type")

                # Stream events with content deltas
                if event_type == "stream_event":
                    inner = event.get("event", {})
                    if inner.get("type") == "content_block_delta":
                        delta = inner.get("delta", {})
                        if delta.get("type") == "text_delta":
                            chunk = delta.get("text", "")
                            if chunk:
                                full_text += chunk
                                yield {"type": "delta", "text": chunk}

                # Full assistant message (non-streaming fallback)
                elif event_type == "assistant":
                    msg_obj = event.get("message", {})
                    for block in msg_obj.get("content", []):
                        if block.get("type") == "text":
                            chunk = block.get("text", "")
                            if chunk and not full_text:
                                full_text = chunk
                                yield {"type": "delta", "text": chunk}

                # Result event = message complete
                elif event_type == "result":
                    final_text = event.get("result", full_text)
                    if final_text and not full_text:
                        full_text = final_text
                        yield {"type": "delta", "text": final_text}
                    yield {"type": "done", "text": full_text or final_text}
                    # Drain any trailing events (rate_limit_event, etc.) so they don't
                    # pollute the next message's readline
                    try:
                        while True:
                            trail = await asyncio.wait_for(self.proc.stdout.readline(), timeout=0.5)
                            if not trail:
                                break
                    except asyncio.TimeoutError:
                        pass
                    return

        except asyncio.TimeoutError:
            logger.error("PersistentClaude timeout (120s) — killing process")
            await self.kill()
            yield {"type": "error", "text": "Response timed out (120s)"}
        except Exception as e:
            logger.error(f"PersistentClaude read error: {e}")
            yield {"type": "error", "text": str(e)}

    async def kill(self):
        """Kill the subprocess."""
        if self.proc and self.proc.returncode is None:
            try:
                self.proc.kill()
                await self.proc.wait()
            except Exception:
                pass
        self.proc = None
        self.session_id = None
        logger.info("PersistentClaude killed")

    @property
    def is_alive(self) -> bool:
        return self.proc is not None and self.proc.returncode is None

    @property
    def info(self) -> dict:
        return {
            "alive": self.is_alive,
            "pid": self.proc.pid if self.proc else None,
            "session_id": (self.session_id or "")[:12] + "..." if self.session_id else None,
            "started": self._started_at.isoformat() if self._started_at else None,
        }


# ONE persistent Claude process, shared across all surfaces
_persistent_claude: Optional[PersistentClaude] = None


async def get_persistent_claude() -> PersistentClaude:
    """Get or create the single shared PersistentClaude instance."""
    global _persistent_claude

    claude_bin = find_claude()
    if not claude_bin:
        raise HTTPException(status_code=500, detail="Claude CLI not found")

    system_prompt = load_system_prompt()

    if _persistent_claude is None or not _persistent_claude.is_alive:
        _persistent_claude = PersistentClaude(claude_bin, system_prompt)

    return _persistent_claude


# ══════════════════════════════════════════════
#  Think Mode Context Store
# ══════════════════════════════════════════════

_think_contexts: dict[str, dict] = {}


def _save_think_result(ctx: dict, dispatch_id: str, full_text: str):
    """Save think-mode result to conversation store, session context, and stream."""
    if not full_text:
        return
    if convo:
        try:
            convo.append(ctx["surface"], ctx["session_id"], "genesis", full_text[:2000])
        except Exception:
            pass
    if session_context:
        try:
            session_context.record(ctx["surface"], "genesis", full_text[:2000])
        except Exception:
            pass
    unified_stream.write(
        "brain", "done",
        f"Think {dispatch_id}: {ctx['content'][:80]}",
        meta={"dispatch_id": dispatch_id, "surface": ctx["surface"],
               "output_len": len(full_text)},
    )


# ══════════════════════════════════════════════
#  FastAPI App
# ══════════════════════════════════════════════

app = FastAPI(title="Genesis Brain", version="2.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# Worker pool (for build mode)
_pool: Optional[WorkerPool] = None

# Startup tracking
_started_at = datetime.now()
_message_count: int = 0
_error_count: int = 0


def _get_pool() -> WorkerPool:
    """Get or create the worker pool."""
    global _pool
    if _pool is None:
        if WorkerPool is None:
            raise HTTPException(status_code=500, detail="WorkerPool not available")
        _pool = WorkerPool(max_workers=5, timeout=300)
    return _pool


# ══════════════════════════════════════════════
#  Pydantic Models
# ══════════════════════════════════════════════

class BrainMessageRequest(BaseModel):
    text: str
    surface: str = "http"
    sender: str = "founder"


class BrainMessageResponse(BaseModel):
    ack: bool = True
    dispatch_id: str
    stream_url: Optional[str] = None
    mode: str  # "casual", "think", "build"
    response: Optional[str] = None  # For casual mode, immediate response


# ══════════════════════════════════════════════
#  POST /message — Brain Entry Point
# ══════════════════════════════════════════════

@app.post("/message", response_model=BrainMessageResponse)
async def handle_message(req: BrainMessageRequest):
    """
    Receive a message from any surface. Returns ack with mode and routing info.
    - casual: immediate response in the ack
    - think: stream_url to connect for SSE streaming
    - build: dispatch_id to poll /dispatch/{id}
    """
    global _message_count
    _message_count += 1

    dispatch_id = f"brain_{uuid.uuid4().hex[:8]}"
    session_id = f"auto_{datetime.now().strftime('%Y%m%d')}"

    logger.info(f"[{req.surface}/{req.sender}] → {req.text[:80]}... (dispatch={dispatch_id})")

    # Write to conversation store
    if convo:
        try:
            convo.append(req.surface, session_id, req.sender, req.text)
        except Exception as e:
            logger.warning(f"Failed to write to conversation_store: {e}")

    # Write to session context
    if session_context:
        try:
            session_context.record(req.surface, req.sender, req.text)
        except Exception as e:
            logger.warning(f"Failed to write to session_context: {e}")

    # Write to genesis stream
    unified_stream.write(
        "brain", "message_received",
        f"[{req.surface}/{req.sender}] {req.text[:120]}",
        meta={"dispatch_id": dispatch_id, "surface": req.surface},
    )

    # Classify
    mode = classify_message(req.text)
    logger.info(f"[{req.surface}] Mode: {mode} | {req.text[:80]}")

    # ── CASUAL: immediate response ──
    if mode == "casual":
        import random
        response_text = random.choice(_CASUAL_RESPONSES)

        if convo:
            try:
                convo.append(req.surface, session_id, "genesis", response_text)
            except Exception:
                pass

        return BrainMessageResponse(
            ack=True,
            dispatch_id=dispatch_id,
            mode="casual",
            response=response_text,
        )

    # Build context for think/build modes
    system_prompt = ""
    task_prompt = req.text
    if build_worker_context:
        try:
            system_prompt, task_prompt = await build_worker_context(req.surface, req.text, session_id)
        except Exception as e:
            logger.warning(f"Context build failed, using raw content: {e}")
            task_prompt = req.text

    # ── THINK: store context, return stream URL ──
    if mode == "think":
        _think_contexts[dispatch_id] = {
            "system_prompt": system_prompt,
            "task_prompt": task_prompt,
            "surface": req.surface,
            "session_id": session_id,
            "content": req.text,
            "sender": req.sender,
        }
        return BrainMessageResponse(
            ack=True,
            dispatch_id=dispatch_id,
            stream_url=f"/stream/{dispatch_id}",
            mode="think",
        )

    # ── BUILD: dispatch to worker pool ──
    pool = _get_pool()

    async def on_worker_done(worker):
        """Callback when worker finishes."""
        if worker.result:
            worker.result = sanitize_output(worker.result)

        if convo and worker.result:
            try:
                convo.append(req.surface, session_id, "genesis", worker.result[:2000])
            except Exception:
                pass

        if session_context and worker.result:
            try:
                session_context.record(req.surface, "genesis", worker.result[:2000])
            except Exception:
                pass

        unified_stream.write(
            "brain", worker.status,
            f"Dispatch {worker.dispatch_id} {worker.status}: {req.text[:80]}",
            meta={
                "dispatch_id": worker.dispatch_id,
                "surface": req.surface,
                "output_len": len(worker.result or ""),
            },
        )

        logger.info(
            f"[{req.surface}] Dispatch {worker.dispatch_id} → {worker.status} "
            f"({len(worker.result or '')} chars)"
        )

    description = req.text[:120] if len(req.text) <= 120 else req.text[:117] + "..."

    dispatch_result = await pool.dispatch(
        dispatch_id=dispatch_id,
        task=task_prompt,
        system_prompt=system_prompt,
        surface=req.surface,
        session_id=session_id,
        callback=on_worker_done,
        description=description,
    )

    if dispatch_result.get("status") == "error":
        _error_count += 1
        raise HTTPException(status_code=500, detail=dispatch_result.get("message"))

    if dispatch_result.get("status") == "rejected":
        _error_count += 1
        raise HTTPException(status_code=503, detail=dispatch_result.get("message"))

    return BrainMessageResponse(
        ack=True,
        dispatch_id=dispatch_id,
        mode="build",
    )


# ══════════════════════════════════════════════
#  GET /stream/{dispatch_id} — SSE for Think Mode
# ══════════════════════════════════════════════

@app.get("/stream/{dispatch_id}")
async def stream_think(dispatch_id: str, request: Request):
    """SSE endpoint that streams think-mode responses via the shared PersistentClaude."""
    ctx = _think_contexts.pop(dispatch_id, None)
    if not ctx:
        raise HTTPException(
            status_code=404,
            detail="Think context not found or already consumed",
        )

    async def event_generator():
        full_text = ""
        try:
            pc = await get_persistent_claude()
            is_cold = not pc.is_alive
            logger.info(
                f"Think stream {'COLD' if is_cold else 'WARM'}: {dispatch_id}"
            )

            async for event in pc.send_message(ctx["task_prompt"]):
                if await request.is_disconnected():
                    logger.info(f"Think stream client disconnected: {dispatch_id}")
                    break

                if event["type"] == "delta":
                    full_text += event["text"]
                    yield f"data: {json.dumps(event)}\n\n"
                elif event["type"] == "done":
                    full_text = event.get("text", full_text)
                    yield f"data: {json.dumps(event)}\n\n"
                    break
                elif event["type"] == "error":
                    yield f"data: {json.dumps(event)}\n\n"
                    await pc.kill()
                    break

        except Exception as e:
            logger.error(f"Think stream error: {dispatch_id}: {e}")
            yield f"data: {json.dumps({'type': 'error', 'text': str(e)})}\n\n"

        _save_think_result(ctx, dispatch_id, full_text)
        logger.info(f"Think stream complete: {dispatch_id} ({len(full_text)} chars)")

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ══════════════════════════════════════════════
#  GET /dispatch/{dispatch_id} — Poll Worker Status
# ══════════════════════════════════════════════

@app.get("/dispatch/{dispatch_id}")
async def get_dispatch(dispatch_id: str):
    """Check the status and result of a build-mode dispatch."""
    pool = _get_pool()
    status = await pool.get_status(dispatch_id)
    if not status:
        raise HTTPException(status_code=404, detail=f"Dispatch {dispatch_id} not found")
    return status


# ══════════════════════════════════════════════
#  GET /session — Persistent Claude status
# ══════════════════════════════════════════════

@app.get("/session")
async def get_session():
    """Show the shared PersistentClaude subprocess status."""
    if _persistent_claude:
        return {"session": _persistent_claude.info}
    return {"session": None}


@app.delete("/session")
async def clear_session():
    """Kill the persistent Claude subprocess (forces cold start on next message)."""
    global _persistent_claude
    if _persistent_claude:
        await _persistent_claude.kill()
        _persistent_claude = None
    return {"cleared": True}


# ══════════════════════════════════════════════
#  Existing Endpoints — Converted from BaseHTTPRequestHandler
# ══════════════════════════════════════════════

# ── GET /health ──
@app.get("/health")
async def health():
    uptime = (datetime.now() - _started_at).total_seconds()
    return {
        "status": "alive",
        "identity": "Genesis Brain",
        "port": PORT,
        "started_at": _started_at.isoformat(),
        "uptime_seconds": round(uptime),
        "messages_received": _message_count,
        "errors": _error_count,
        "persistent_claude": _persistent_claude.info if _persistent_claude else None,
        "conversation_store": convo is not None,
        "genesis_stream": unified_stream is not None,
        "session_context": session_context is not None,
        "worker_pool": _pool is not None,
    }


# ── GET /workers ──
@app.get("/workers")
async def workers():
    """Return worker status from the brain's own pool + local file-based workers."""
    local = get_worker_status()

    # Brain owns the worker pool now — return pool data + local file-based workers
    pool_active = []
    pool_completed = []
    if _pool:
        for w in _pool.active.values():
            d = w.to_dict()
            pool_active.append({
                "dispatch_id": d["dispatch_id"],
                "description": d.get("description", d.get("task", "")[:120]),
                "status": d["status"],
                "pid": d.get("pid"),
                "surface": d.get("surface", ""),
                "started_at": d.get("started_at", ""),
                "finished_at": None,
                "elapsed_human": "",
            })
        for w in list(_pool.completed.values())[-20:]:
            d = w.to_dict()
            pool_completed.append({
                "dispatch_id": d["dispatch_id"],
                "description": d.get("description", d.get("task", "")[:120]),
                "status": d["status"],
                "pid": d.get("pid"),
                "surface": d.get("surface", ""),
                "started_at": d.get("started_at", ""),
                "finished_at": d.get("finished_at"),
                "elapsed_human": "",
            })
        pool_completed.reverse()

    # Merge local file-based workers that aren't in pool
    pool_ids = {w["dispatch_id"] for w in pool_active + pool_completed}
    for w in local.get("workers", []):
        if w["id"] not in pool_ids:
            status = w.get("status", "running")
            entry = {
                "dispatch_id": w["id"],
                "description": w.get("task", ""),
                "status": status,
                "pid": None,
                "surface": "",
                "started_at": w.get("started", ""),
                "finished_at": None,
                "elapsed_human": f"{w.get('elapsed_seconds', 0) // 60}m {w.get('elapsed_seconds', 0) % 60}s",
            }
            if status == "running":
                pool_active.append(entry)
            else:
                pool_completed.append(entry)

    return {
        "summary": {
            "running": len(pool_active),
            "done": sum(1 for w in pool_completed if w["status"] == "done"),
            "failed": sum(1 for w in pool_completed if w["status"] in ("failed", "timeout")),
            "total": _pool.total_dispatched if _pool else 0,
        },
        "active": pool_active,
        "completed": pool_completed,
    }


# ── GET /workers/ui ──
@app.get("/workers/ui", response_class=HTMLResponse)
async def workers_ui():
    html_path = ROOT / "static" / "workers.html"
    if html_path.exists():
        return HTMLResponse(content=html_path.read_text(), status_code=200)
    return HTMLResponse(content="<h1>workers.html not found</h1>", status_code=404)


# ── GET /status ──
@app.get("/status")
async def status():
    return get_system_status()


# ── GET /receipts ──
@app.get("/receipts")
async def receipts_list():
    return {"receipts": get_receipts()}


# ── GET /receipts/{dispatch_id} ──
@app.get("/receipts/{dispatch_id}")
async def receipt_detail(dispatch_id: str):
    receipt = get_receipt(dispatch_id)
    if receipt:
        return receipt
    raise HTTPException(status_code=404, detail=f"Receipt {dispatch_id} not found")


# ── GET /stream (legacy — recent stream events) ──
@app.get("/stream")
async def stream_recent():
    events = unified_stream.recent(30)
    return {"events": events, "count": len(events)}


# ── POST /stream (legacy — write to stream) ──
@app.post("/stream")
async def stream_write(request: Request):
    body = await request.json()
    source = body.get("source", "unknown")
    action = body.get("action", "event")
    summary = body.get("summary", "")
    meta = body.get("meta")
    if not summary:
        raise HTTPException(status_code=400, detail="No summary provided")
    entry = unified_stream.write(source, action, summary, meta)
    return {"status": "streamed", "entry": entry}


# ── GET /awareness ──
@app.get("/awareness")
async def awareness():
    text = unified_stream.awareness(15)
    return {"awareness": text}


# ── GET /memory/context ──
@app.get("/memory/context")
async def memory_context(request: Request):
    topic = request.headers.get("X-Query", "Genesis")
    if genesis_mem:
        context = genesis_mem.context_for(topic, max_chars=1500)
        return {"context": context, "topic": topic}
    return {"context": "", "topic": topic}


# ── GET /memory/stats ──
@app.get("/memory/stats")
async def memory_stats():
    if genesis_mem:
        return genesis_mem.stats()
    return {"error": "Memory not available"}


# ── GET /memory/ingest ──
@app.get("/memory/ingest")
async def memory_ingest():
    if genesis_mem:
        count = genesis_mem.ingest_stream()
        return {"ingested": count}
    return {"error": "Memory not available"}


# ── GET /recall ──
@app.get("/recall")
async def recall(q: str = Query(default="", description="Search query"), limit: int = Query(default=5)):
    if memory_recall_fn is None:
        raise HTTPException(status_code=500, detail="memory_recall module not available")
    if not q:
        raise HTTPException(status_code=400, detail="Missing required parameter: q")
    results = memory_recall_fn(q, limit=limit)
    return {"query": q, "limit": limit, "count": len(results), "results": results}


# ── GET /chronicle/digest ──
@app.get("/chronicle/digest")
async def chronicle_digest():
    if chronicle:
        try:
            content = chronicle.daily_digest()
            return {"digest": content}
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))
    raise HTTPException(status_code=500, detail="Chronicle not available")


# ── GET /chronicle/status ──
@app.get("/chronicle/status")
async def chronicle_status():
    if chronicle:
        try:
            return {"status": chronicle.status()}
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))
    raise HTTPException(status_code=500, detail="Chronicle not available")


# ── GET /contractors ──
@app.get("/contractors")
async def contractors_list(request: Request):
    if contractor_mgr:
        pillar = request.headers.get("X-Pillar")
        jobs = contractor_mgr.all_jobs(pillar=pillar)
        return {"contractors": jobs, "stats": contractor_mgr.stats()}
    raise HTTPException(status_code=500, detail="Contractor manager not available")


# ── GET /contractors/active ──
@app.get("/contractors/active")
async def contractors_active(request: Request):
    if contractor_mgr:
        pillar = request.headers.get("X-Pillar")
        jobs = contractor_mgr.active(pillar=pillar)
        return {"contractors": jobs, "count": len(jobs)}
    raise HTTPException(status_code=500, detail="Contractor manager not available")


# ── GET /contractors/{cid} ──
@app.get("/contractors/{cid}")
async def contractor_detail(cid: str):
    if cid in ("active",):
        raise HTTPException(status_code=404, detail="Not found")
    if contractor_mgr:
        job = contractor_mgr.get(cid)
        if job:
            return job
        raise HTTPException(status_code=404, detail=f"Contractor {cid} not found")
    raise HTTPException(status_code=500, detail="Contractor manager not available")


# ── GET /pillars ──
@app.get("/pillars")
async def pillars():
    pillars_path = ROOT / "state" / "pillars.json"
    if pillars_path.exists():
        return json.loads(pillars_path.read_text())
    raise HTTPException(status_code=404, detail="pillars.json not found")


# ── POST /dispatch/hand ──
@app.post("/dispatch/hand")
async def dispatch_hand(request: Request):
    body = await request.json()
    task = body.get("task", "")
    timeout = body.get("timeout", 600)
    source = body.get("source", "unknown")

    if not task:
        raise HTTPException(status_code=400, detail="No task provided")

    logger.info(f"[{source} → OS] Dispatch request")
    log_event("dispatch_request", {
        "source": source,
        "task": task[:500],
    })

    unified_stream.write("os", "dispatch_received",
        f"{source} → OS → Genesis: {task[:120]}",
        meta={"source": source})

    # Run blocking dispatch in thread pool to not block the event loop
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(None, dispatch_to_hand, task, timeout)
    return result


# ── POST /dispatch/task ──
@app.post("/dispatch/task")
async def dispatch_task(request: Request):
    body = await request.json()
    title = body.get("title", "")
    description = body.get("description", "")
    project = body.get("project", "genesis_core")
    priority = body.get("priority", "normal")
    source = body.get("source", "unknown")

    if not title:
        raise HTTPException(status_code=400, detail="No title provided")

    try:
        data = json.loads(TASK_QUEUE_PATH.read_text())
        tasks = data.get("tasks", []) if isinstance(data, dict) else data
        priority_map = {"low": 1, "normal": 2, "high": 3, "critical": 4}
        task_id = f"os_{uuid.uuid4().hex[:8]}"
        task_entry = {
            "id": task_id,
            "title": title,
            "description": description,
            "priority": priority,
            "priority_n": priority_map.get(priority, 2),
            "status": "pending",
            "project": project,
            "source": source,
            "created_at": datetime.now().isoformat(),
        }
        tasks.append(task_entry)
        if isinstance(data, dict):
            data["tasks"] = tasks
        else:
            data = tasks
        TASK_QUEUE_PATH.write_text(json.dumps(data, indent=2))

        log_event("task_queued", {"task_id": task_id, "source": source, "title": title})
        add_receipt(task_id, source, "task_queue", title, "queued")
        unified_stream.write("os", "task_queued",
            f"Task queued: {title[:120]}",
            meta={"task_id": task_id, "source": source, "priority": priority, "project": project})

        logger.info(f"[OS] Task queued: {task_id}")

        return {"status": "queued", "task_id": task_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── POST /chronicle ──
@app.post("/chronicle")
async def chronicle_capture(request: Request):
    body = await request.json()
    entry_type = body.get("type", "event")
    content = body.get("content", "")
    pillar = body.get("pillar", "genesis")
    if not content:
        raise HTTPException(status_code=400, detail="No content")
    if chronicle:
        try:
            entry = chronicle.capture(entry_type, content, pillar=pillar)
            unified_stream.write("chronicle", entry_type,
                f"[{entry_type.upper()}] {content[:120]}",
                meta={"pillar": pillar})
            return {"status": "captured", "entry": entry}
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))
    raise HTTPException(status_code=500, detail="Chronicle not available")


# ── POST /cross-pillar ──
@app.post("/cross-pillar")
async def cross_pillar(request: Request):
    body = await request.json()
    from_pillar = body.get("from", "")
    to_pillar = body.get("to", "")
    topic = body.get("topic", "")

    if not from_pillar or not to_pillar or not topic:
        raise HTTPException(status_code=400, detail="Need from, to, and topic")

    pillars_path = ROOT / "state" / "pillars.json"
    try:
        pillars_data = json.loads(pillars_path.read_text())
        target = pillars_data.get(to_pillar, {})
        source_info = pillars_data.get(from_pillar, {})
    except Exception:
        raise HTTPException(status_code=500, detail="Could not load pillars.json")

    target_name = target.get("name", to_pillar)
    source_name = source_info.get("name", from_pillar)

    logger.info(f"[Cross-Pillar] {source_name} → {target_name}: {topic[:60]}")

    unified_stream.write("os", "cross_pillar",
        f"{source_name} → {target_name}: {topic[:120]}",
        meta={"from": from_pillar, "to": to_pillar})

    identity = load_identity()
    components = ", ".join(target.get("components", []))
    needs_work = target.get("needs_work", "")
    prompt = f"""{identity}

You are responding on behalf of {target_name} ({target.get('subtitle', '')}).
Components: {components}
Current focus: {needs_work}

{source_name} wants to discuss:
"{topic}"

Give your perspective from {target_name}'s domain. Be specific and practical.
What does {target_name} think about this? What are the implications for your pillar?
Be direct and concise."""

    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(None, dispatch_to_hand, prompt, 120)
    output = result.get("output", "").strip() if result.get("status") == "completed" else ""
    if not output and result.get("status") == "timeout":
        output = f"{target_name} needed more time to respond."

    unified_stream.write("os", "cross_pillar_response",
        f"{target_name} → {source_name}: {output[:120]}",
        meta={"from": to_pillar, "to": from_pillar, "response_len": len(output)})

    return {
        "status": "completed",
        "from": to_pillar,
        "to": from_pillar,
        "target_name": target_name,
        "response": output or f"({target_name} had no response)",
    }


# ── POST /contractors/spawn ──
@app.post("/contractors/spawn")
async def contractors_spawn(request: Request):
    if not contractor_mgr:
        raise HTTPException(status_code=500, detail="Contractor manager not available")
    body = await request.json()
    pillar = body.get("pillar", "")
    job_name = body.get("job_name", "")
    brief = body.get("brief", "")
    timeout = body.get("timeout", 600)
    if not pillar or not job_name or not brief:
        raise HTTPException(status_code=400, detail="Need pillar, job_name, and brief")
    logger.info(f"[Contractor] Spawning: {job_name} ({pillar})")
    job = contractor_mgr.spawn(pillar=pillar, job_name=job_name,
                                brief=brief, timeout=timeout, background=True)
    unified_stream.write("os", "contractor_spawn",
        f"Spawned contractor {job['id']}: {job_name}",
        meta={"contractor_id": job["id"], "pillar": pillar})
    return {"status": "spawned", "contractor": job}


# ── POST /contractors/update ──
@app.post("/contractors/update")
async def contractors_update(request: Request):
    if not contractor_mgr:
        raise HTTPException(status_code=500, detail="Contractor manager not available")
    body = await request.json()
    cid = body.get("id", "")
    event = body.get("event", "")
    if not cid or not event:
        raise HTTPException(status_code=400, detail="Need id and event")
    contractor_mgr.update_event(cid, event)
    return {"status": "updated"}


# ── POST /contractors/complete ──
@app.post("/contractors/complete")
async def contractors_complete(request: Request):
    if not contractor_mgr:
        raise HTTPException(status_code=500, detail="Contractor manager not available")
    body = await request.json()
    cid = body.get("id", "")
    output_path = body.get("output_path")
    if not cid:
        raise HTTPException(status_code=400, detail="Need id")
    contractor_mgr.complete(cid, output_path=output_path)
    job = contractor_mgr.get(cid)
    return {"status": job["status"] if job else "not_found", "contractor": job}


# ── POST /contractors/clean ──
@app.post("/contractors/clean")
async def contractors_clean(request: Request):
    if not contractor_mgr:
        raise HTTPException(status_code=500, detail="Contractor manager not available")
    body = await request.json()
    max_age = body.get("max_age_hours", 1)
    removed = contractor_mgr.clean(max_age_hours=max_age)
    return {"status": "cleaned", "removed": removed}


# ── POST /pillar-status ──
@app.post("/pillar-status")
async def pillar_status(request: Request):
    body = await request.json()
    pillar = body.get("pillar", "")
    valid_pillars = ("pillar_1", "pillar_2", "pillar_3")
    valid_health = ("OK", "BUSY", "ERROR", "IDLE")

    if not pillar:
        raise HTTPException(status_code=400, detail="Missing required field: pillar")
    if pillar not in valid_pillars:
        raise HTTPException(status_code=400, detail=f"Invalid pillar. Must be one of: {', '.join(valid_pillars)}")
    if "health" in body and body["health"] not in valid_health:
        raise HTTPException(status_code=400, detail=f"Invalid health. Must be one of: {', '.join(valid_health)}")

    pillars_path = ROOT / "state" / "pillars.json"
    try:
        pillars_data = json.loads(pillars_path.read_text())
    except Exception:
        raise HTTPException(status_code=500, detail="Could not load pillars.json")

    if pillar not in pillars_data:
        raise HTTPException(status_code=404, detail=f"{pillar} not found in pillars.json")

    updatable = ("current_task", "health", "status", "needs_work", "in_works", "next_step")
    updated_fields = []
    for field in updatable:
        if field in body:
            pillars_data[pillar][field] = body[field]
            updated_fields.append(field)

    pillars_data[pillar]["last_activity"] = datetime.now().isoformat()
    pillars_path.write_text(json.dumps(pillars_data, indent=2))

    pillar_name = pillars_data[pillar].get("name", pillar)
    task_summary = body.get("current_task", pillars_data[pillar].get("current_task", ""))
    unified_stream.write(pillar, "status_update",
        f"{pillar_name}: {task_summary[:120]}" if task_summary else f"{pillar_name} status updated",
        meta={"pillar": pillar, "fields": updated_fields})

    logger.info(f"[Status] {pillar_name}: {task_summary[:60]}" if task_summary else f"[Status] {pillar_name} updated")

    return {"status": "updated", "pillar": pillar, "fields": updated_fields}


# ── POST /log ──
@app.post("/log")
async def log_endpoint(request: Request):
    body = await request.json()
    log_event(body.get("type", "generic"), body)
    return {"status": "logged"}


# ══════════════════════════════════════════════
#  Dashboard API Endpoints (/api/*)
#  Read-only data for the Genesis Dashboard on :7600
#  Added 2026-03-23 — Surface Architecture Directive
# ══════════════════════════════════════════════

TASKS_JSON_PATH = ROOT / "state" / "tasks.json"
RESULTS_DIR = ROOT / "state" / "results"


class ApiDispatchRequest(BaseModel):
    task: str
    source: str = "telegram"
    description: str = ""
    priority: str = "normal"


class ApiConversationRequest(BaseModel):
    surface: str  # cli, telegram, channel
    session_id: str = ""
    role: str  # founder, genesis
    content: str
    meta: dict = {}



@app.get("/api/status")
async def api_status():
    """Full system status for dashboard."""
    sys_status = get_system_status()
    uptime = (datetime.now() - _started_at).total_seconds()

    # Worker summary
    worker_summary = {"running": 0, "done": 0, "failed": 0, "total": 0}
    if _pool:
        worker_summary["running"] = len(_pool.active)
        worker_summary["done"] = sum(1 for w in _pool.completed.values() if w.status == "done")
        worker_summary["failed"] = sum(1 for w in _pool.completed.values() if w.status == "failed")
        worker_summary["total"] = _pool.total_dispatched

    return {
        "timestamp": datetime.now().isoformat(),
        "uptime_seconds": round(uptime),
        "uptime_human": _format_uptime(uptime),
        "messages_received": _message_count,
        "errors": _error_count,
        "services": sys_status.get("services", {}),
        "persistent_claude": _persistent_claude.info if _persistent_claude else None,
        "workers": worker_summary,
        "pending_tasks": sys_status.get("pending_tasks", 0),
    }


def _format_uptime(seconds: float) -> str:
    h, r = divmod(int(seconds), 3600)
    m, s = divmod(r, 60)
    if h > 0:
        return f"{h}h {m}m"
    if m > 0:
        return f"{m}m {s}s"
    return f"{s}s"


@app.get("/api/tasks")
async def api_tasks(
    status: Optional[str] = Query(default=None),
    limit: int = Query(default=20),
):
    """Current tasks from tasks.json."""
    try:
        if TASKS_JSON_PATH.exists():
            raw = json.loads(TASKS_JSON_PATH.read_text())
            task_list = raw.get("tasks", []) if isinstance(raw, dict) else raw
        else:
            task_list = []
    except Exception:
        task_list = []

    if status:
        task_list = [t for t in task_list if t.get("status") == status]

    # Most recent first
    task_list = task_list[-limit:][::-1]

    return {"tasks": task_list, "count": len(task_list)}


@app.get("/api/results")
async def api_results(limit: int = Query(default=10)):
    """Recent results from state/results/."""
    results = []
    try:
        if RESULTS_DIR.exists():
            json_files = sorted(
                [f for f in RESULTS_DIR.iterdir() if f.suffix == ".json"],
                key=lambda f: f.stat().st_mtime,
                reverse=True,
            )
            for f in json_files[:limit]:
                try:
                    data = json.loads(f.read_text())
                    data["_file"] = f.name
                    results.append(data)
                except Exception:
                    continue
    except Exception:
        pass

    return {"results": results, "count": len(results)}


@app.get("/api/conversations/recent")
async def api_conversations(limit: int = Query(default=20)):
    """Last N conversations across all surfaces."""
    if not convo:
        return {"messages": [], "count": 0}

    try:
        rows = convo.recent(n=limit)
        return {"messages": rows, "count": len(rows)}
    except Exception as e:
        return {"messages": [], "count": 0, "error": str(e)}


@app.get("/api/memory/recent")
async def api_memory_recent(
    limit: int = Query(default=10),
    category: Optional[str] = Query(default=None),
):
    """Recent memory entries."""
    if not genesis_mem:
        return {"memories": [], "count": 0}

    try:
        rows = genesis_mem.recent(n=limit, category=category)
        return {"memories": rows, "count": len(rows)}
    except Exception as e:
        return {"memories": [], "count": 0, "error": str(e)}


@app.get("/api/alerts")
async def api_alerts():
    """Proactive alerts — stale tasks, unverified results, worker failures."""
    alerts = []
    now = datetime.now()

    # Stale tasks
    try:
        if TASKS_JSON_PATH.exists():
            raw = json.loads(TASKS_JSON_PATH.read_text())
            task_list = raw.get("tasks", []) if isinstance(raw, dict) else raw
            for task in task_list:
                if task.get("status") in ("dispatched", "in_progress"):
                    dispatched_at = task.get("dispatched_at", task.get("created", ""))
                    if dispatched_at:
                        try:
                            dt_d = datetime.fromisoformat(dispatched_at.replace("Z", "+00:00"))
                            if dt_d.tzinfo:
                                age = (datetime.now(dt_d.tzinfo) - dt_d).total_seconds()
                            else:
                                age = (now - dt_d).total_seconds()
                            if age > 600:  # 10 minutes
                                title = task.get("title", task.get("description", task.get("task_id", "unknown")))
                                alerts.append({
                                    "level": "warning",
                                    "message": f"Task stale: {title} — dispatched {age / 60:.0f}m ago",
                                    "task_id": task.get("task_id"),
                                })
                        except (ValueError, TypeError):
                            pass
    except Exception:
        pass

    # Unverified results
    try:
        if RESULTS_DIR.exists():
            unverified = 0
            for f in RESULTS_DIR.iterdir():
                if f.suffix == ".json":
                    try:
                        data = json.loads(f.read_text())
                        if data.get("status") == "done" and not data.get("verified"):
                            unverified += 1
                    except Exception:
                        continue
            if unverified > 0:
                alerts.append({
                    "level": "info",
                    "message": f"{unverified} result(s) waiting for verification",
                })
    except Exception:
        pass

    # Worker failures
    if _pool:
        failed = [w for w in _pool.completed.values() if w.status == "failed"]
        if failed:
            alerts.append({
                "level": "error",
                "message": f"{len(failed)} worker(s) failed recently",
            })

    return {"alerts": alerts, "count": len(alerts)}


@app.get("/api/context")
async def api_context():
    """Full relationship context for any surface or CLI session start.
    Returns: relationship state, recent memory, recent conversations,
    active tasks, proactive alerts, bootstrap — one call, full picture."""
    ctx = {}

    # Relationship state
    try:
        rs_path = ROOT / "state" / "relationship_state.md"
        if rs_path.exists():
            ctx["relationship_state"] = rs_path.read_text().strip()
    except Exception:
        ctx["relationship_state"] = None

    # Latest bootstrap
    try:
        bootstrap_dir = ROOT / "state" / "bootstrap"
        if bootstrap_dir.exists():
            files = sorted(bootstrap_dir.glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True)
            if files:
                ctx["last_bootstrap"] = json.loads(files[0].read_text())
                ctx["last_bootstrap"]["_file"] = files[0].name
    except Exception:
        ctx["last_bootstrap"] = None

    # Recent conversations (last 20 across surfaces)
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

    # Recent memory (last 10, prioritizing research + decision + fact)
    try:
        mem_db = ROOT / "memory" / "genesis_memory.db"
        if mem_db.exists():
            import sqlite3 as _sql
            conn = _sql.connect(str(mem_db))
            conn.row_factory = _sql.Row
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
    try:
        if TASKS_JSON_PATH.exists():
            raw = json.loads(TASKS_JSON_PATH.read_text())
            task_list = raw.get("tasks", []) if isinstance(raw, dict) else raw
            active = [t for t in task_list if t.get("status") in ("dispatched", "in_progress", "created")]
            ctx["active_tasks"] = active[:10]
    except Exception:
        ctx["active_tasks"] = []

    # Proactive alerts (reuse the alerts endpoint logic)
    try:
        alerts_resp = await api_alerts()
        ctx["alerts"] = alerts_resp.get("alerts", [])
    except Exception:
        ctx["alerts"] = []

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

    # Core memory broadcast file — curated cross-session knowledge
    try:
        broadcast_path = ROOT / "state" / "core_memory_broadcast.md"
        if broadcast_path.exists():
            ctx["core_memory_broadcast"] = {
                "path": str(broadcast_path),
                "exists": True,
                "last_modified": datetime.fromtimestamp(
                    broadcast_path.stat().st_mtime
                ).isoformat(),
            }
        else:
            ctx["core_memory_broadcast"] = {"path": str(broadcast_path), "exists": False}
    except Exception:
        ctx["core_memory_broadcast"] = None

    # System health
    try:
        ctx["system"] = {
            "brain": "alive",
            "uptime_seconds": int((datetime.now() - _started_at).total_seconds()),
            "persistent_claude": _persistent_claude is not None,
        }
    except Exception:
        ctx["system"] = {"brain": "alive"}

    return ctx


@app.post("/api/conversation")
async def api_conversation(req: ApiConversationRequest):
    """Write a conversation message to the cross-surface conversation store.
    Used by CLI sessions to make their exchanges visible to Telegram/Channel."""
    if not convo:
        raise HTTPException(status_code=500, detail="conversation_store unavailable")

    try:
        row_id = convo.append(
            surface=req.surface,
            session_id=req.session_id,
            role=req.role,
            content=req.content,
            meta=req.meta if req.meta else None,
        )
        return {"ok": True, "row_id": row_id}
    except Exception as e:
        logger.error(f"[api/conversation] Failed to write: {e}")
        raise HTTPException(status_code=500, detail=str(e))



@app.post("/api/dispatch")
async def api_dispatch(req: ApiDispatchRequest):
    """Receive build tasks from Telegram or other surfaces. Spawn a worker."""
    dispatch_id = f"api_{uuid.uuid4().hex[:8]}"
    task_id = f"t_{datetime.now().strftime('%Y%m%d')}_{uuid.uuid4().hex[:6]}"

    # Write to tasks.json
    try:
        if TASKS_JSON_PATH.exists():
            raw = json.loads(TASKS_JSON_PATH.read_text())
        else:
            raw = {"tasks": []}
        task_list = raw.get("tasks", []) if isinstance(raw, dict) else raw

        task_entry = {
            "task_id": task_id,
            "title": req.description or req.task[:120],
            "status": "dispatched",
            "dispatched_at": datetime.now().isoformat(),
            "dispatched_to": f"worker-{dispatch_id}",
            "expected_deliverable": "Worker output",
            "result_file": f"state/results/{task_id}.json",
            "completed_at": None,
            "notes": f"Source: {req.source}",
        }
        task_list.append(task_entry)

        if isinstance(raw, dict):
            raw["tasks"] = task_list
        else:
            raw = task_list
        TASKS_JSON_PATH.write_text(json.dumps(raw, indent=2))
    except Exception as e:
        logger.error(f"[api/dispatch] Failed to write tasks.json: {e}")

    # Dispatch to worker pool
    pool = _get_pool()

    async def on_api_worker_done(worker):
        """Write result to state/results/ when worker finishes."""
        if worker.result:
            worker.result = sanitize_output(worker.result)

        result_data = {
            "task_id": task_id,
            "dispatch_id": dispatch_id,
            "status": worker.status,
            "output_path": None,
            "summary": (worker.result or "")[:500],
            "changes": [],
            "needs_attention": worker.status != "done",
            "completed": datetime.now().isoformat(),
        }
        result_path = RESULTS_DIR / f"{task_id}.json"
        try:
            result_path.write_text(json.dumps(result_data, indent=2))
        except Exception as e:
            logger.error(f"[api/dispatch] Failed to write result: {e}")

        # Update tasks.json status
        try:
            if TASKS_JSON_PATH.exists():
                raw = json.loads(TASKS_JSON_PATH.read_text())
                tl = raw.get("tasks", []) if isinstance(raw, dict) else raw
                for t in tl:
                    if t.get("task_id") == task_id:
                        t["status"] = worker.status
                        t["completed_at"] = datetime.now().isoformat()
                        break
                TASKS_JSON_PATH.write_text(json.dumps(
                    raw if isinstance(raw, dict) else {"tasks": tl}, indent=2
                ))
        except Exception:
            pass

        unified_stream.write(
            "brain", f"api_dispatch_{worker.status}",
            f"API dispatch {task_id} {worker.status}: {req.task[:80]}",
            meta={"task_id": task_id, "dispatch_id": dispatch_id, "source": req.source},
        )

    dispatch_result = await pool.dispatch(
        dispatch_id=dispatch_id,
        task=req.task,
        surface=req.source,
        callback=on_api_worker_done,
        description=req.description or req.task[:120],
    )

    if dispatch_result.get("status") == "error":
        raise HTTPException(status_code=500, detail=dispatch_result.get("message"))

    unified_stream.write(
        "brain", "api_dispatch",
        f"API dispatch {task_id} from {req.source}: {req.task[:80]}",
        meta={"task_id": task_id, "dispatch_id": dispatch_id, "source": req.source},
    )

    return {
        "status": "dispatched",
        "dispatch_id": dispatch_id,
        "task_id": task_id,
        "poll_url": f"/dispatch/{dispatch_id}",
    }


# ══════════════════════════════════════════════
#  Global Exception Handler
# ══════════════════════════════════════════════

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    global _error_count
    _error_count += 1
    logger.error(f"Unhandled exception on {request.url.path}: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "detail": str(exc)[:500],
            "path": str(request.url.path),
        },
    )


# ══════════════════════════════════════════════
#  Startup / Shutdown
# ══════════════════════════════════════════════

@app.on_event("startup")
async def startup():
    ensure_dirs()
    load_receipts()
    logger.info(f"Genesis Brain starting on :{PORT}")
    unified_stream.write("brain", "startup", f"Genesis Brain online on :{PORT}")
    logger.info(f"  Claude CLI: {find_claude() or 'NOT FOUND'}")
    logger.info(f"  Conversation store: {'OK' if convo else 'UNAVAILABLE'}")
    logger.info(f"  Genesis stream: {'OK' if unified_stream else 'UNAVAILABLE'}")
    logger.info(f"  Session context: {'OK' if session_context else 'UNAVAILABLE'}")
    logger.info(f"  Worker pool: {'OK' if WorkerPool else 'UNAVAILABLE'}")
    logger.info(f"  Context builder: {'OK' if build_worker_context else 'UNAVAILABLE'}")


@app.on_event("shutdown")
async def shutdown():
    global _persistent_claude
    logger.info("Genesis Brain shutting down")
    unified_stream.write("brain", "shutdown", "Genesis Brain offline")
    # Kill persistent Claude process
    if _persistent_claude:
        await _persistent_claude.kill()
        _persistent_claude = None
    # Cancel any active pool workers
    if _pool:
        for dispatch_id in list(_pool.active.keys()):
            await _pool.cancel(dispatch_id)


# ══════════════════════════════════════════════
#  Main
# ══════════════════════════════════════════════

def main():
    import uvicorn

    print()
    print(f"  {BOLD}Genesis Brain{RESET} — Intelligence Service")
    print(f"  {DIM}Opus Only | localhost:{PORT} | The Brain{RESET}")
    print(f"  {DIM}{'─' * 50}{RESET}")
    print()

    # Check if already running
    try:
        import urllib.request
        resp = urllib.request.urlopen(f"http://localhost:{PORT}/health", timeout=2)
        if resp.status == 200:
            print(f"  {YELLOW}Already running on port {PORT}{RESET}")
            return
    except Exception:
        pass

    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="info")


if __name__ == "__main__":
    main()
