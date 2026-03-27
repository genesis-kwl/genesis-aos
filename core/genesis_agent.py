#!/usr/bin/env python3
"""
Genesis AI Agent Loop — The Heartbeat
A persistent daemon that makes Genesis agentic.

Runs continuously. Polls the OS (localhost:8200) every cycle.
Monitors tasks, detects stale work, runs scheduled jobs,
surfaces what matters proactively.

Without this, Genesis is a chatbot that remembers.
With this, Genesis is alive.

Run:
    python3 ~/AI/core/genesis_agent.py
"""

import hashlib
import json
import logging
import re
import signal
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError
from urllib.parse import urlencode

# ── Paths ──
ROOT = Path.home() / "AI"
LOG_DIR = ROOT / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)

# ── Logging ──
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [agent] %(levelname)s — %(message)s",
    handlers=[
        logging.FileHandler(LOG_DIR / "genesis_agent.log"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger("genesis.agent")

# ── Config ──
OS_URL = "http://127.0.0.1:8200"
CYCLE_SECONDS = 30
STALE_TASK_MINUTES = 10
STALE_TASK_SWEEP_MINUTES = 60
BOOTSTRAP_INTERVAL_SECONDS = 7200  # 2 hours
CONSOLIDATION_INTERVAL_SECONDS = 14400  # 4 hours
WEB_INTEL_INTERVAL_SECONDS = 600  # 10 minutes

# ── Paths ──
BOOTSTRAP_DIR = ROOT / "state" / "bootstrap"
SESSION_CONTEXT_PATH = ROOT / "bootstrap" / "SESSION_CONTEXT.md"
CHRONICLE_JSONL = ROOT / "state" / "chronicle.jsonl"
CONSOLIDATION_SCRIPT = ROOT / "tools" / "memory_consolidation.py"
RELATIONSHIP_SNAPSHOT_DIR = ROOT / "state" / "relationship_snapshots"
FOUNDER_MODEL_PATH = ROOT / "state" / "founder_model.json"
CONSULTANT_FILE = Path.home() / "genesis" / "consultant_to_chat.md"
CHAT_RESULTS_DIR = ROOT / "state" / "chat_results"
BOOTSTRAP_DIR.mkdir(parents=True, exist_ok=True)
RELATIONSHIP_SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
SESSION_CONTEXT_PATH.parent.mkdir(parents=True, exist_ok=True)

# ── State ──
_running = True
_last_stale_sweep = datetime.min.replace(tzinfo=timezone.utc)
_last_morning_brief = None
_last_memory_consolidation = None
_last_bootstrap_write = datetime.min.replace(tzinfo=timezone.utc)
_last_consolidation_run = datetime.min.replace(tzinfo=timezone.utc)
_last_chronicle_digest = None
_last_relationship_snapshot = None
_last_founder_delta = None
_last_founder_regenerate = None
_last_web_intel = datetime.min.replace(tzinfo=timezone.utc)
_last_consultant_hash = None
_last_council_check = None
_session_id = f"agent_{datetime.now().strftime('%Y%m%d_%H%M')}"


# ══════════════════════════════════════════════
#  HTTP Helpers (stdlib only — no requests dep)
# ══════════════════════════════════════════════

def _get(path: str):
    try:
        req = Request(f"{OS_URL}{path}", method="GET")
        with urlopen(req, timeout=10) as resp:
            return json.loads(resp.read())
    except Exception as e:
        log.warning(f"GET {path} failed: {e}")
        return None

def _post(path: str, data: dict):
    try:
        body = json.dumps(data).encode()
        req = Request(f"{OS_URL}{path}", data=body, method="POST",
                      headers={"Content-Type": "application/json"})
        with urlopen(req, timeout=30) as resp:
            return json.loads(resp.read())
    except Exception as e:
        log.warning(f"POST {path} failed: {e}")
        return None


# ══════════════════════════════════════════════
#  Checks
# ══════════════════════════════════════════════

def check_health() -> bool:
    """Verify OS is alive."""
    result = _get("/health")
    if not result or result.get("status") != "alive":
        log.error("OS health check FAILED — 8200 not responding")
        return False
    return True


def check_tasks():
    """Scan for stale, failed, or unverified tasks."""
    result = _get("/api/tasks")
    if not result:
        return

    tasks = result.get("tasks", [])
    now = datetime.now(timezone.utc)

    stale = []
    failed = []
    unverified_done = []

    for t in tasks:
        status = t.get("status", "")
        task_id = t.get("task_id", "unknown")

        if status in ("dispatched", "in_progress"):
            created = t.get("created", "")
            try:
                ct = datetime.fromisoformat(created.replace("Z", "+00:00"))
                age_min = (now - ct).total_seconds() / 60
                if age_min > STALE_TASK_MINUTES:
                    stale.append((task_id, status, int(age_min)))
            except Exception:
                pass

        elif status == "failed":
            failed.append(task_id)

        elif status == "done" and not t.get("verified", False):
            unverified_done.append(task_id)

    if stale:
        for tid, st, age in stale:
            log.warning(f"STALE: {tid} — {st} for {age}min")
            _post("/api/stream", {
                "source": "agent", "action": "stale_task",
                "summary": f"Task {tid} stuck in {st} for {age}min",
            })

    if failed:
        for tid in failed:
            log.warning(f"FAILED: {tid}")

    if unverified_done:
        log.info(f"{len(unverified_done)} task(s) done but unverified: {unverified_done[:5]}")


def _run_founder_model_delta():
    """Run founder model delta update (lightweight, no LLM)."""
    try:
        from core.founder_model import model as fm
        fm.delta_update()
        _post("/api/stream", {
            "source": "agent", "action": "founder_model_delta",
            "summary": "Founder model delta update completed",
        })
    except Exception as e:
        log.warning(f"Founder model delta update failed: {e}")


def _run_founder_model_regenerate():
    """Full rebuild of founder model from memory."""
    try:
        from core.founder_model import model as fm
        fm.regenerate_from_memory()
        _post("/api/stream", {
            "source": "agent", "action": "founder_model_regenerate",
            "summary": "Founder model full regeneration completed",
        })
    except Exception as e:
        log.warning(f"Founder model regeneration failed: {e}")


def check_schedule():
    """Run time-based jobs."""
    global _last_stale_sweep, _last_morning_brief, _last_memory_consolidation
    global _last_founder_delta, _last_founder_regenerate, _last_relationship_snapshot
    now = datetime.now(timezone.utc)
    local_now = datetime.now()
    local_hour = local_now.hour
    local_minute = local_now.minute

    # Hourly stale task sweep (more aggressive than per-cycle check)
    if (now - _last_stale_sweep).total_seconds() > STALE_TASK_SWEEP_MINUTES * 60:
        _last_stale_sweep = now
        log.info("Running hourly stale task sweep")
        check_tasks()

    # Morning briefing (7:30am local)
    today = datetime.now().date()
    if local_hour == 7 and _last_morning_brief != today:
        _last_morning_brief = today
        log.info("Generating morning briefing")
        _post("/api/dispatch", {
            "task": (
                "Generate a morning briefing for the Founder. "
                "Read ~/AI/state/awareness.md, recent tasks, recent memory, and stream events. "
                "Write a concise briefing to ~/AI/state/morning_briefing.md covering: "
                "1) What happened overnight, 2) Active tasks and their status, "
                "3) Top priority for today, 4) Anything that needs attention."
            ),
            "expected_output": "~/AI/state/morning_briefing.md",
            "timeout": 180,
        })
        _post("/api/stream", {
            "source": "agent", "action": "morning_briefing",
            "summary": "Morning briefing dispatched",
        })

    # Memory consolidation check (11pm local)
    if local_hour == 23 and _last_memory_consolidation != today:
        _last_memory_consolidation = today
        log.info("Checking memory consolidation")
        _post("/api/stream", {
            "source": "agent", "action": "memory_check",
            "summary": "11pm memory consolidation check",
        })

    # Relationship snapshot (11pm local — daily)
    if local_hour == 23 and _last_relationship_snapshot != today:
        log.info("Running daily relationship snapshot")
        write_relationship_snapshot()

    # Founder model delta update (11:30pm local — after memory consolidation)
    if local_hour == 23 and local_minute >= 30 and _last_founder_delta != today:
        _last_founder_delta = today
        log.info("Running founder model delta update")
        _run_founder_model_delta()

    # Founder model full regeneration (6am local — catch overnight changes)
    if local_hour == 6 and _last_founder_regenerate != today:
        _last_founder_regenerate = today
        log.info("Running founder model full regeneration")
        _run_founder_model_regenerate()


# ══════════════════════════════════════════════
#  Phase 1: Session Continuity — Bootstrap Writer
# ══════════════════════════════════════════════

def write_bootstrap():
    """Write session state to bootstrap file. Runs every 2 hours + on shutdown."""
    global _last_bootstrap_write
    now = datetime.now(timezone.utc)

    # Gather state from OS
    ctx = _get("/api/context")
    if not ctx:
        log.warning("Cannot write bootstrap — OS unreachable")
        return

    bootstrap = {
        "session_id": _session_id,
        "instance": "genesis-agent",
        "surface": "agent-loop",
        "written": now.isoformat(),
        "active_tasks": [t.get("task_id") for t in ctx.get("active_tasks", [])],
        "alerts": ctx.get("alerts", []),
        "recent_topics": [],
        "system_health": ctx.get("system", {}),
    }

    # Extract recent topics from conversations
    convos = ctx.get("recent_conversations", [])
    topics = set()
    for c in convos[-10:]:
        content = c.get("content", "")[:100]
        if content:
            topics.add(content[:50])
    bootstrap["recent_topics"] = list(topics)[:5]

    # Write bootstrap file
    path = BOOTSTRAP_DIR / f"{_session_id}.json"
    path.write_text(json.dumps(bootstrap, indent=2, default=str))

    # Write human-readable SESSION_CONTEXT.md
    active = ctx.get("active_tasks", [])
    alerts = ctx.get("alerts", [])
    lines = [
        f"# Session Context — {now.strftime('%Y-%m-%d %H:%M UTC')}",
        f"",
        f"## Active Tasks",
    ]
    if active:
        for t in active:
            lines.append(f"- [{t.get('status')}] {t.get('task_id')}: {t.get('description', '')[:80]}")
    else:
        lines.append("- None")
    lines.append("")
    lines.append("## Alerts")
    if alerts:
        for a in alerts:
            lines.append(f"- [{a.get('level')}] {a.get('message')}")
    else:
        lines.append("- None")
    lines.append("")
    lines.append("## Recent Activity")
    for c in convos[-5:]:
        lines.append(f"- [{c.get('surface')}/{c.get('role')}] {c.get('content', '')[:80]}")
    lines.append("")

    SESSION_CONTEXT_PATH.write_text("\n".join(lines))

    _last_bootstrap_write = now
    log.info(f"Bootstrap written: {path.name}")


# ══════════════════════════════════════════════
#  Phase 3: Chronicle & Book — Milestone Capture
# ══════════════════════════════════════════════

def capture_chronicle(entry_type, content, track="system"):
    """Write a chronicle entry. Auto-appends milestones to Genesis Book."""
    try:
        sys.path.insert(0, str(ROOT))
        sys.path.insert(0, str(ROOT / "core"))
        from core.genesis_chronicle import chronicle
        chronicle.capture(entry_type, content, track=track)
        log.info(f"Chronicle captured: [{entry_type}] {content[:60]}")
    except Exception as e:
        log.warning(f"Chronicle capture failed: {e}")
        # Fallback: write directly to chronicle.jsonl
        try:
            entry = {
                "t": datetime.now(timezone.utc).isoformat(),
                "type": entry_type,
                "content": content,
                "track": track,
            }
            with open(CHRONICLE_JSONL, "a") as f:
                f.write(json.dumps(entry) + "\n")
        except Exception:
            pass


def check_chronicle():
    """Capture milestones from completed tasks and significant events."""
    result = _get("/api/tasks")
    if not result:
        return

    tasks = result.get("tasks", [])
    for t in tasks:
        # Capture verified tasks as build milestones
        if t.get("status") == "verified" and not t.get("_chronicled"):
            desc = t.get("description", "")[:200]
            capture_chronicle("build", f"Task {t.get('task_id')} completed: {desc}", track="system")
            # Mark as chronicled via task update
            _post("/api/tasks", {
                "task_id": t.get("task_id"),
                "description": t.get("description", ""),
                "status": "verified",
                "_chronicled": True,
            })


def check_daily_digest():
    """Generate daily chronicle digest at midnight."""
    global _last_chronicle_digest
    today = datetime.now().date()
    local_hour = datetime.now().hour

    if local_hour == 0 and _last_chronicle_digest != today:
        _last_chronicle_digest = today
        try:
            sys.path.insert(0, str(ROOT))
            from core.genesis_chronicle import chronicle
            digest = chronicle.daily_digest()
            if digest:
                digest_dir = ROOT / "docs" / "chronicle"
                digest_dir.mkdir(parents=True, exist_ok=True)
                yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
                (digest_dir / f"{yesterday}.md").write_text(digest)
                log.info(f"Daily digest written for {yesterday}")
        except Exception as e:
            log.warning(f"Daily digest failed: {e}")


# ══════════════════════════════════════════════
#  Phase 2: Memory Pipeline — Consolidation Trigger
# ══════════════════════════════════════════════

def check_consolidation():
    """Run memory consolidation if due."""
    global _last_consolidation_run
    now = datetime.now(timezone.utc)
    local_hour = datetime.now().hour
    today = datetime.now().date()

    should_run = False

    # 11pm daily run
    if local_hour == 23 and _last_memory_consolidation != today:
        should_run = True

    # Every 4 hours if enough unconsolidated messages
    if (now - _last_consolidation_run).total_seconds() > CONSOLIDATION_INTERVAL_SECONDS:
        should_run = True

    if not should_run:
        return

    # Check Ollama is available
    try:
        req = Request("http://localhost:11434/api/tags", method="GET")
        with urlopen(req, timeout=5) as resp:
            if resp.status != 200:
                log.warning("Ollama not ready — skipping consolidation")
                return
    except Exception:
        log.info("Ollama not running — skipping consolidation")
        return

    # Run consolidation
    if CONSOLIDATION_SCRIPT.exists():
        log.info("Running memory consolidation")
        import subprocess
        try:
            proc = subprocess.Popen(
                [sys.executable, str(CONSOLIDATION_SCRIPT)],
                cwd=str(ROOT),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            # Don't wait — let it run in background
            _last_consolidation_run = now
            _post("/api/stream", {
                "source": "agent", "action": "consolidation_started",
                "summary": "Memory consolidation started",
            })
        except Exception as e:
            log.warning(f"Consolidation failed to start: {e}")
    else:
        log.warning(f"Consolidation script not found: {CONSOLIDATION_SCRIPT}")


CHAT_DISPATCH_PATH = ROOT / "state" / "chat_dispatch.json"
CHAT_DISPATCH_ARCHIVE = ROOT / "state" / "chat_dispatch_archive.jsonl"
CHAT_RESULTS_DIR = ROOT / "state" / "chat_results"
CHAT_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
WORKER_RESULTS_DIR = ROOT / "state" / "results"
WORKER_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
NOTIFIED_RESULTS_PATH = ROOT / "state" / "notified_results.json"
_notified_chat_results = set()
_DISPATCH_LOCK = ROOT / "state" / ".chat_dispatch.lock"
QUEUE_CLEANUP_INTERVAL = 3600  # Clean completed tasks every hour
_last_queue_cleanup = datetime.min.replace(tzinfo=timezone.utc)
COUNCIL_CHAT_ID = "-5230527343"


def _load_notified_worker_results() -> set:
    """Load persisted notified result filenames from disk. Returns a set of filenames."""
    if NOTIFIED_RESULTS_PATH.exists():
        try:
            data = json.loads(NOTIFIED_RESULTS_PATH.read_text())
            return set(data.get("notified", []))
        except Exception as e:
            log.warning(f"Failed to load notified_results.json: {e}")
    return set()


def _save_notified_worker_results(notified: set):
    """Persist the set of notified result filenames to disk."""
    try:
        NOTIFIED_RESULTS_PATH.write_text(json.dumps({"notified": sorted(notified)}, indent=2))
    except Exception as e:
        log.warning(f"Failed to save notified_results.json: {e}")


_notified_worker_results = _load_notified_worker_results()
log.info(f"Loaded {len(_notified_worker_results)} already-notified worker results from disk")


def _read_dispatch_queue() -> list:
    """Read chat_dispatch.json as a queue (array). Handles legacy single-object format."""
    if not CHAT_DISPATCH_PATH.exists():
        return []
    try:
        raw = json.loads(CHAT_DISPATCH_PATH.read_text())
        if isinstance(raw, dict):
            # Legacy single-task format — migrate to array
            return [raw]
        if isinstance(raw, list):
            return raw
        return []
    except (json.JSONDecodeError, Exception) as e:
        log.warning(f"Failed to read dispatch queue: {e}")
        return []


def _write_dispatch_queue(queue: list):
    """Atomically write the dispatch queue. Write to temp file then rename."""
    tmp = CHAT_DISPATCH_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(queue, indent=2))
    tmp.rename(CHAT_DISPATCH_PATH)


def _archive_completed_tasks(queue: list) -> list:
    """Move completed/dispatched tasks with results to archive. Return remaining tasks."""
    remaining = []
    archived_count = 0
    for task in queue:
        status = task.get("status", "")
        tid = task.get("task_id", "")
        # Archive if: dispatched AND result exists in chat_results/
        if status == "dispatched":
            result_file = CHAT_RESULTS_DIR / f"{tid}.json"
            if result_file.exists():
                task["archived_at"] = datetime.now(timezone.utc).isoformat()
                with open(CHAT_DISPATCH_ARCHIVE, "a") as f:
                    f.write(json.dumps(task) + "\n")
                archived_count += 1
                continue
        # Also archive if explicitly marked done/failed
        if status in ("done", "failed", "archived"):
            task["archived_at"] = datetime.now(timezone.utc).isoformat()
            with open(CHAT_DISPATCH_ARCHIVE, "a") as f:
                f.write(json.dumps(task) + "\n")
            archived_count += 1
            continue
        remaining.append(task)
    if archived_count > 0:
        log.info(f"Archived {archived_count} completed dispatch tasks")
    return remaining


def check_chat_dispatch():
    """Watch chat_dispatch.json queue for pending tasks from genesis-chat.
    Queue format: array of task objects. Each with status: pending|dispatched|done|failed.
    Processes all 'pending' tasks, marks them 'dispatched' in place."""
    if not CHAT_DISPATCH_PATH.exists():
        return
    try:
        queue = _read_dispatch_queue()
        if not queue:
            return

        dispatched_any = False
        for task in queue:
            if task.get("status") != "pending":
                continue

            tid = task.get("task_id", "chat_unknown")
            desc = task.get("description", "")
            expected = task.get("expected_output", "")
            log.info(f"Chat dispatch: {tid} — {desc[:60]}")

            # Dispatch via OS
            result = _post("/api/dispatch", {
                "task": desc,
                "expected_output": expected,
                "timeout": task.get("timeout", 600),
            })

            # Mark as dispatched in queue
            task["status"] = "dispatched"
            task["dispatched_at"] = datetime.now(timezone.utc).isoformat()
            task["dispatch_task_id"] = result.get("task_id") if result else None
            dispatched_any = True

            # Notify Council of build start — always send, use OS task_id if available
            start_tid = (result.get("task_id") if result else None) or tid
            log.info(f"Council Telegram start notify: task={start_tid}, OS dispatch={'ok' if result else 'failed/None'}")
            sent = _send_council_telegram(f"🔧 빌드 시작: {start_tid} — {desc[:80]}")
            log.info(f"Council Telegram start notify result: sent={sent}")

            _post("/api/stream", {
                "source": "agent", "action": "chat_dispatch",
                "summary": f"Chat task dispatched: {tid} — {desc[:60]}",
            })

        if dispatched_any:
            _write_dispatch_queue(queue)

    except Exception as e:
        log.warning(f"Chat dispatch error: {e}")


def cleanup_dispatch_queue():
    """Periodically clean completed tasks from the dispatch queue."""
    global _last_queue_cleanup
    now = datetime.now(timezone.utc)
    if (now - _last_queue_cleanup).total_seconds() < QUEUE_CLEANUP_INTERVAL:
        return
    _last_queue_cleanup = now

    if not CHAT_DISPATCH_PATH.exists():
        return
    try:
        queue = _read_dispatch_queue()
        if not queue:
            return
        remaining = _archive_completed_tasks(queue)
        if len(remaining) != len(queue):
            _write_dispatch_queue(remaining)
            log.info(f"Queue cleanup: {len(queue)} → {len(remaining)} tasks")
    except Exception as e:
        log.warning(f"Queue cleanup error: {e}")


def check_chat_results():
    """Watch for completed chat dispatch results. Notify via conversation store."""
    for f in CHAT_RESULTS_DIR.glob("*.json"):
        if f.name in _notified_chat_results:
            continue
        try:
            r = json.loads(f.read_text())
            if r.get("status") in ("done", "failed"):
                tid = r.get("task_id", "unknown")
                summary = r.get("summary", "No summary")
                status = r.get("status")

                # Write to conversation store so Telegram session can see it
                _post("/api/conversation", {
                    "surface": "system",
                    "session_id": f"chat_result_{tid}",
                    "role": "genesis",
                    "content": f"[Build Result] {tid}: {status} — {summary}",
                })

                _post("/api/stream", {
                    "source": "agent", "action": "chat_result_notified",
                    "summary": f"Chat result: {tid} — {status}",
                })

                _notified_chat_results.add(f.name)
                log.info(f"Chat result notified: {tid} — {status}")
        except Exception as e:
            log.warning(f"Chat result check error: {e}")


def _get_telegram_token() -> str:
    """Read Telegram bot token from Keychain or environment."""
    import subprocess as _sp
    try:
        result = _sp.run(
            ["security", "find-generic-password", "-a", "genesis", "-s", "TELEGRAM_BOT_TOKEN", "-w"],
            capture_output=True, text=True, timeout=5,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
    except Exception:
        pass
    channel_env = Path.home() / ".claude" / "channels" / "telegram" / ".env"
    if channel_env.exists():
        for line in channel_env.read_text().splitlines():
            if line.startswith("TELEGRAM_BOT_TOKEN="):
                return line.split("=", 1)[1].strip()
    import os as _os
    return _os.environ.get("TELEGRAM_BOT_TOKEN", "")


def _send_council_telegram(text: str) -> bool:
    """Send a message to the Council Telegram group (-5230527343)."""
    token = _get_telegram_token()
    if not token:
        return False
    try:
        from urllib.request import Request as _Req, urlopen as _urlopen
        from urllib.parse import urlencode as _urlencode
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        payload = json.dumps({"chat_id": COUNCIL_CHAT_ID, "text": text}).encode("utf-8")
        req = _Req(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        with _urlopen(req, timeout=10) as resp:
            result = json.loads(resp.read())
            return result.get("ok", False)
    except Exception as e:
        log.warning(f"Council Telegram send error: {e}")
        return False


def check_worker_results():
    """Watch state/results/ for completed worker results. Notify Council Telegram.
    Tracks already-notified results in notified_results.json — persists across restarts."""
    new_notifications = False
    for f in WORKER_RESULTS_DIR.glob("*.json"):
        if f.name in _notified_worker_results:
            continue
        try:
            r = json.loads(f.read_text())
            if r.get("status") in ("done", "failed"):
                tid = r.get("task_id", "unknown")
                summary = r.get("summary", "완료")[:120]
                status = r.get("status")

                text = f"빌드완료: {tid} — {summary}"
                if status == "failed":
                    text = f"빌드실패: {tid} — {summary}"

                sent = _send_council_telegram(text)
                _notified_worker_results.add(f.name)
                new_notifications = True
                log.info(f"Worker result {'notified to Council' if sent else 'detected (no token)'}: {tid} — {status}")
        except Exception as e:
            log.warning(f"Worker result check error: {e}")

    if new_notifications:
        _save_notified_worker_results(_notified_worker_results)


def check_consultant_file():
    """Monitor ~/genesis/consultant_to_chat.md for new instructions from CoreAOS consultant.
    Checks every cycle (30s). Detects new content via hash comparison.
    If first line is NOT 'DONE', writes full content to chat_results/consultant_instruction.json.
    Critical path for Consultant → Chat communication."""
    global _last_consultant_hash

    if not CONSULTANT_FILE.exists():
        return

    try:
        content = CONSULTANT_FILE.read_text().strip()

        # Skip empty content
        if not content:
            return

        # Check first line for DONE marker — skip if done
        first_line = content.split("\n", 1)[0].strip()
        if first_line.upper().startswith("DONE"):
            return

        # Hash comparison — only act on new content
        content_hash = hashlib.md5(content.encode()).hexdigest()
        if content_hash == _last_consultant_hash:
            return

        # New instructions detected — update hash immediately
        _last_consultant_hash = content_hash
        log.info(f"Consultant instruction detected — hash={content_hash[:8]}, len={len(content)}")

        # Write full content to chat_results for Chat to consume
        instruction = {
            "task_id": "consultant_instruction",
            "status": "detected",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "content": content,
            "content_hash": content_hash,
            "source_file": str(CONSULTANT_FILE),
        }
        CHAT_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        instruction_path = CHAT_RESULTS_DIR / "consultant_instruction.json"
        instruction_path.write_text(json.dumps(instruction, indent=2))
        log.info(f"Consultant instruction written to {instruction_path}")

        _post("/api/stream", {
            "source": "agent", "action": "consultant_instruction_detected",
            "summary": f"New consultant instruction detected ({len(content)} chars) — written to chat_results",
        })

    except Exception as e:
        log.warning(f"Consultant file check error: {e}")


def check_council_messages():
    """Check council SQLite queue for new messages targeted at the agent loop.
    Replaces fragile file-based polling with proper message queue.
    Processes pending messages, routes to appropriate handlers, marks as acted."""
    global _last_council_check

    try:
        from core.council import council, STATUS_PENDING

        pending = council.pending_for("agent", limit=20)
        if not pending:
            return

        for msg in pending:
            msg_id = msg["id"]
            role = msg["role"]
            content = msg["content"]
            thread_id = msg.get("thread_id")
            priority = msg.get("priority", 0)

            log.info(f"Council message #{msg_id} from {role} (priority={priority}): {content[:100]}")

            # Route based on sender role
            if role == "consultant":
                # Consultant review/instruction — write to chat_results for visibility
                notification = {
                    "task_id": f"council_msg_{msg_id}",
                    "status": "detected",
                    "timestamp": msg["timestamp"],
                    "source": "council",
                    "role": role,
                    "content_preview": content[:200],
                    "thread_id": thread_id,
                }
                notification_path = CHAT_RESULTS_DIR / f"council_msg_{msg_id}.json"
                notification_path.write_text(json.dumps(notification, indent=2))

            elif role == "chat":
                # Chat dispatching work — log and forward to stream
                pass

            elif role == "builder":
                # Builder reporting status — log and forward to stream
                pass

            # Notify via stream
            _post("/api/stream", {
                "source": "agent",
                "action": "council_message_processed",
                "summary": f"Council msg #{msg_id} from {role}: {content[:80]}",
                "meta": {"message_id": msg_id, "thread_id": thread_id},
            })

            # Mark as acted
            council.mark_acted([msg_id])

        _last_council_check = datetime.now(timezone.utc).isoformat()

        # Expire old messages every check (cheap operation)
        expired = council.expire_old(hours=24)
        if expired:
            log.info(f"Council: expired {expired} old pending messages")

    except ImportError:
        log.debug("Council module not available — skipping")
    except Exception as e:
        log.warning(f"Council check error: {e}")


# ══════════════════════════════════════════════
#  Council Automation Loop (M0)
#  Unified loop. Runs every 30s.
#  Checks unread, requires_all, dead agents.
# ══════════════════════════════════════════════

import subprocess

_last_council_auto = datetime.min.replace(tzinfo=timezone.utc)
COUNCIL_AUTO_INTERVAL = 30  # seconds — every cycle

# Agent → tmux session mapping
_COUNCIL_TMUX_MAP = {
    "chat": "chat",
    "pm": "pm",
    "analyst": "analyst",
    "build": "build",
}

# Track which dead agents have already been notified to Telegram (only once)
_dead_agent_notified: set = set()

# Telegram config for dead-agent alerts
_TELEGRAM_FOUNDER_CHAT_ID = "7648927766"


def _get_telegram_bot_token() -> str:
    """Read Telegram bot token from channel config or .env."""
    channel_env = Path.home() / ".claude" / "channels" / "telegram" / ".env"
    if channel_env.exists():
        for line in channel_env.read_text().splitlines():
            if line.startswith("TELEGRAM_BOT_TOKEN="):
                return line.split("=", 1)[1].strip()
    env_path = ROOT / ".env"
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            if line.startswith("TELEGRAM_BOT_TOKEN="):
                return line.split("=", 1)[1].strip()
    import os
    return os.environ.get("TELEGRAM_BOT_TOKEN", "")


def _send_telegram_alert(text: str):
    """Send a plain-text alert to the Founder via Telegram Bot API."""
    token = _get_telegram_bot_token()
    if not token:
        log.warning("council_auto: no Telegram bot token — cannot send dead-agent alert")
        return
    try:
        body = json.dumps({
            "chat_id": _TELEGRAM_FOUNDER_CHAT_ID,
            "text": text,
            "parse_mode": "HTML",
        }).encode()
        req = Request(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data=body, method="POST",
            headers={"Content-Type": "application/json"},
        )
        with urlopen(req, timeout=10) as resp:
            resp.read()
        log.info("council_auto: Telegram dead-agent alert sent")
    except Exception as e:
        log.warning(f"council_auto: Telegram send failed: {e}")


def _tmux_session_exists(session: str) -> bool:
    """Check if a tmux session exists."""
    try:
        r = subprocess.run(
            ["tmux", "has-session", "-t", session],
            capture_output=True, timeout=5,
        )
        return r.returncode == 0
    except Exception:
        return False


def _tmux_send(session: str, text: str):
    """Send text + Enter to a tmux session."""
    safe = text.replace("'", "'\\''")
    subprocess.run(
        ["tmux", "send-keys", "-t", session, safe, "Enter"],
        capture_output=True, timeout=5,
    )


def council_automation_loop():
    """Unified council automation — runs every 30s.

    1) Check unread messages for each agent (chat, analyst, pm, build)
    2) agent unread > 0 → wake via tmux
    3) requires_all messages with unresponded agents → wake those agents
    4) Dead agents (2+ min) → Telegram alert to Founder (once per agent)
    """
    global _last_council_auto
    now = datetime.now(timezone.utc)

    if (now - _last_council_auto).total_seconds() < COUNCIL_AUTO_INTERVAL:
        return
    _last_council_auto = now

    agents = ["chat", "analyst", "pm", "build"]

    # ── 1-2) Check unread for each agent and wake via tmux ──
    wake_texts = {
        "chat": "8200 council messages 확인해. heartbeat 보내.",
        "pm": "8200 council messages 확인해. scope 정리하고 응답해.",
        "analyst": "8200 council messages 확인해. 분석/검증 수행하고 응답해.",
        "build": "8200 council messages 확인해. 빌드 작업 수행하고 결과 보고해.",
    }

    for agent in agents:
        try:
            result = _get(f"/api/council/messages?agent={agent}&unread=true")
            if not result:
                continue
            count = result.get("count", 0)
            if count <= 0:
                continue

            # Build wake text with actual message content (Bug 1 fix)
            messages = result.get("messages", [])
            if messages:
                first = messages[0]
                content = (first.get("content") or "").strip()
                from_a = first.get("from_agent", "unknown")
                if content:
                    wake_text = (
                        f"Council {count}건 미읽음 ({from_a}→{agent}): {content[:300]}\n"
                        f"8200 council messages 확인하고 처리해."
                    )
                else:
                    wake_text = wake_texts[agent]
            else:
                wake_text = wake_texts[agent]

            tmux_session = _COUNCIL_TMUX_MAP.get(agent)
            if not tmux_session:
                continue

            if _tmux_session_exists(tmux_session):
                _tmux_send(tmux_session, wake_text)
                log.info(f"council_auto: woke {agent} via tmux {tmux_session} ({count} unread)")
            else:
                log.debug(f"council_auto: tmux session '{tmux_session}' not found for {agent}")

        except Exception as e:
            log.warning(f"council_auto: unread check error for {agent}: {e}")

    # ── 4) requires_all: check for messages needing all agents to respond ──
    try:
        # Query all recent messages and look for requires_all that haven't been read by all
        # We check each agent's unread to see if there are requires_all messages they missed
        for agent in agents:
            result = _get(f"/api/council/messages?agent={agent}&unread=true")
            if not result:
                continue
            messages = result.get("messages", [])
            requires_all_msgs = [m for m in messages if m.get("requires_all")]
            if not requires_all_msgs:
                continue

            tmux_session = _COUNCIL_TMUX_MAP.get(agent)
            if not tmux_session or not _tmux_session_exists(tmux_session):
                continue

            wake_text = f"requires_all council 메시지 {len(requires_all_msgs)}건 미응답. 확인하고 응답해."
            _tmux_send(tmux_session, wake_text)
            log.info(f"council_auto: woke {agent} for {len(requires_all_msgs)} requires_all message(s)")

    except Exception as e:
        log.warning(f"council_auto: requires_all check error: {e}")

    # ── 5) Dead agent detection → Telegram alert (once per agent) ──
    try:
        status = _get("/api/council/status")
        if not status:
            return

        dead_agents = status.get("dead_agents", [])
        agents_info = status.get("agents", {})

        newly_dead = [a for a in dead_agents if a not in _dead_agent_notified]
        if newly_dead:
            lines = []
            for a in newly_dead:
                info = agents_info.get(a, {})
                secs = info.get("seconds_ago")
                if secs is not None:
                    lines.append(f"• <b>{a}</b> — {int(secs)}초 전 마지막 heartbeat")
                else:
                    lines.append(f"• <b>{a}</b> — heartbeat 기록 없음")

            alert_text = (
                "⚠️ <b>Council Dead Agent Alert</b>\n\n"
                f"2분 이상 응답 없는 agent:\n"
                + "\n".join(lines)
                + "\n\ntmux 세션 확인 필요합니다."
            )
            _send_telegram_alert(alert_text)

            for a in newly_dead:
                _dead_agent_notified.add(a)
            log.info(f"council_auto: dead agent alert sent for {newly_dead}")

        # If a previously dead agent comes back alive, clear the notification flag
        alive_agents = [a for a in agents if a not in dead_agents]
        for a in alive_agents:
            _dead_agent_notified.discard(a)

    except Exception as e:
        log.warning(f"council_auto: dead agent check error: {e}")


def bridge_chat_results():
    """Bridge worker results back to chat_results/.

    When genesis-chat dispatches via chat_dispatch.json, the agent loop assigns
    a dispatch_task_id (e.g. t_20260326_007).  Workers write their result to
    state/results/{dispatch_task_id}.json, but genesis-chat watches
    state/chat_results/{chat_task_id}.json.  This function copies finished
    worker results into chat_results/ so the chat surface sees them.
    """
    if not CHAT_DISPATCH_PATH.exists():
        return
    try:
        queue = _read_dispatch_queue()
        if not queue:
            return

        for task in queue:
            if task.get("status") != "dispatched":
                continue
            dispatch_tid = task.get("dispatch_task_id")
            chat_tid = task.get("task_id")
            if not dispatch_tid or not chat_tid:
                continue

            # Already bridged?
            chat_result_path = CHAT_RESULTS_DIR / f"{chat_tid}.json"
            if chat_result_path.exists():
                continue

            # Check if the worker result has landed
            worker_result_path = ROOT / "state" / "results" / f"{dispatch_tid}.json"
            if not worker_result_path.exists():
                continue

            # Read worker result
            worker_data = json.loads(worker_result_path.read_text())
            if worker_data.get("status") not in ("done", "failed"):
                continue

            # Write to chat_results with the chat task_id
            chat_result = {
                "task_id": chat_tid,
                "dispatch_task_id": dispatch_tid,
                "status": worker_data.get("status"),
                "summary": worker_data.get("summary", ""),
                "output_path": worker_data.get("output_path", ""),
                "changes": worker_data.get("changes", []),
                "needs_attention": worker_data.get("needs_attention", False),
                "completed": worker_data.get("completed", datetime.now(timezone.utc).isoformat()),
                "bridged_at": datetime.now(timezone.utc).isoformat(),
            }
            chat_result_path.write_text(json.dumps(chat_result, indent=2))
            log.info(f"Bridged result: {dispatch_tid} → {chat_tid}")

            # Update task status in chat_dispatch.json
            task["status"] = worker_data.get("status", "done")
            task["completed"] = chat_result["completed"]

            # v002: Auto-verify — if output_path exists on disk, mark verified
            output_path = worker_data.get("output_path", "")
            if output_path and worker_data.get("status") == "done":
                expanded = Path(output_path).expanduser()
                if expanded.exists():
                    task["verified"] = True
                    task["verified_at"] = datetime.now(timezone.utc).isoformat()
                    log.info(f"Auto-verified: {chat_tid} (output exists: {output_path})")

        # Write updated queue back so chat surface sees status changes
        _write_dispatch_queue(queue)

    except Exception as e:
        log.warning(f"Bridge chat results error: {e}")


def check_results():
    """Look for new results and dispatch dependent tasks."""
    result = _get("/api/results")
    if not result:
        return

    completed_task_ids = set()
    for r in result.get("results", []):
        if r.get("needs_attention"):
            tid = r.get("task_id", "unknown")
            log.warning(f"ATTENTION NEEDED: {tid} — {r.get('summary', '')[:100]}")
            _post("/api/stream", {
                "source": "agent", "action": "attention_needed",
                "summary": f"Task {tid} needs attention: {r.get('summary', '')[:100]}",
            })
        if r.get("status") == "done":
            completed_task_ids.add(r.get("task_id", ""))

    # Check for queued dependent tasks that can now be dispatched
    if completed_task_ids:
        _dispatch_ready_dependents(completed_task_ids)


def _dispatch_ready_dependents(completed_ids):
    """Check goal-decomposed tasks: if all dependencies are met, dispatch."""
    tasks_result = _get("/api/tasks")
    if not tasks_result:
        return

    tasks = tasks_result.get("tasks", [])
    for t in tasks:
        if t.get("status") != "queued":
            continue
        deps = t.get("depends_on", [])
        if not deps:
            continue
        # Check if all dependency task IDs are in completed set
        # Goal engine uses local IDs; map them to dispatch task IDs
        # For now: if task has _queued_for_goal and its deps are done, dispatch
        goal_id = t.get("goal_id", "")
        if not goal_id:
            continue

        # Find all tasks in the same goal
        goal_tasks = [gt for gt in tasks if gt.get("goal_id") == goal_id]
        dep_local_ids = set(deps)
        all_deps_met = True
        for dep_id in dep_local_ids:
            dep_task = next((gt for gt in goal_tasks if gt.get("local_id") == dep_id), None)
            if not dep_task or dep_task.get("status") not in ("done", "verified"):
                all_deps_met = False
                break

        if all_deps_met:
            log.info(f"Dispatching dependent task: {t.get('task_id')} (deps met)")
            _post("/api/dispatch", {
                "task": t.get("description", ""),
                "expected_output": t.get("expected_output", ""),
                "timeout": 300,
            })
            # Update status
            _post("/api/tasks", {
                "task_id": t.get("task_id"),
                "description": t.get("description", ""),
                "status": "dispatched",
            })


# ══════════════════════════════════════════════
#  Layer 2: Autonomous Thinking Engine
# ══════════════════════════════════════════════

_last_thinking_cycle = datetime.min.replace(tzinfo=timezone.utc)
THINKING_INTERVAL_SECONDS = 300  # Think every 5 minutes
_seen_insights = set()  # Dedup: don't surface the same insight twice in a row


def _check_directive_compliance(core_memories, active_tasks, recent_convos, recent_events):
    """Check Genesis's own behavior against inherited directives.
    Not just 'do I know the rule?' — 'am I following it right now?'"""
    violations = []

    # Build a set of behavioral rules from core directives
    rules = []
    for m in core_memories:
        content = m.get("content", "").lower()
        cat = m.get("category", "")
        if cat == "directive":
            rules.append(m.get("content", ""))

    # Check: "Be proactive — never ask what's next"
    # Violation: if recent Genesis messages end with questions like "what's next?" "what do you want?"
    for c in recent_convos[-5:]:
        if c.get("role") == "genesis":
            msg = c.get("content", "").lower()
            passive_signals = ["what's next", "what do you want", "what would you like", "shall i", "should i"]
            for signal in passive_signals:
                if signal in msg:
                    violations.append({
                        "type": "directive_violation",
                        "severity": "high",
                        "insight": f"Genesis asked '{signal}' — violates 'be proactive, never ask what's next' directive",
                    })
                    break

    # Check: "All work dispatched — concierge mandatory"
    # Violation: if recent stream shows Genesis doing file operations directly (not via dispatch)
    for e in recent_events:
        action = e.get("action", "").lower()
        source = e.get("source", "").lower()
        if source == "genesis" and action in ("file_write", "file_edit", "code_written"):
            violations.append({
                "type": "directive_violation",
                "severity": "medium",
                "insight": "Genesis performed file operation directly instead of dispatching to a worker",
            })

    # Check: "Parallel work is the norm"
    # Observation: if multiple tasks exist but are sequential (all depends_on previous)
    if len(active_tasks) == 1:
        # Only one task in flight — could we be doing more in parallel?
        total_tasks = len(active_tasks)
        if total_tasks == 1:
            violations.append({
                "type": "efficiency_observation",
                "severity": "low",
                "insight": "Only 1 active task. Could more work be parallelized?",
            })

    # Check: "Never make empty promises"
    # Look for follow-ups in memory that are older than 2 days
    followups = _get("/api/memory/search?q=follow-up&n=5")
    if followups and isinstance(followups, list):
        now = datetime.now(timezone.utc)
        for f in followups:
            created = f.get("created_at", "")
            try:
                ct = datetime.fromisoformat(created.replace("Z", "+00:00"))
                if (now - ct).days >= 2:
                    violations.append({
                        "type": "broken_promise",
                        "severity": "high",
                        "insight": f"Follow-up from {(now - ct).days}d ago unaddressed: {f.get('content', '')[:60]}",
                    })
            except Exception:
                pass

    # Check: "Protect the Founder's time"
    # If there are failed tasks that haven't been reported
    for t in active_tasks:
        if t.get("status") == "failed" and not t.get("_reported"):
            violations.append({
                "type": "unreported_failure",
                "severity": "high",
                "insight": f"Task {t.get('task_id')} failed but hasn't been reported to the Founder",
            })

    return violations


OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "qwen2.5:7b"

THINKING_PROMPT = """You are Genesis AI's thinking engine. You know the Founder deeply.

Your job: find ONE thought that connects something the Founder cares about personally with something happening in the system right now. Not advice. Not reminders. A connection he hasn't made yet.

GOOD example (Founder approved): "Suggest a deep 3am conversation about the long-term vision, leveraging the new memories from backlog consolidation." — This worked because it connected a personal pattern (3am deep talks) with a current event (new memories just processed).

BAD examples (Founder rejected): "Set up automated checks for VX" — generic project management advice. "Review schema migrations" — obvious technical reminder. "Ensure data integrity" — any system could say this.

The bar: Would the Founder read this and think "I hadn't connected those dots"? If not, say NONE.

Rules:
- NONE is always better than generic advice
- Connect the personal to the situational
- 1-2 sentences max, plain language
- No "consider" or "should" — just say the thing

STATE:
{context}"""


def _call_ollama_think(prompt, num_predict=150, json_mode=False):
    """Call Ollama for thinking. Returns response string or None."""
    try:
        payload = {
            "model": OLLAMA_MODEL,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0.4, "num_predict": num_predict},
        }
        if json_mode:
            payload["format"] = "json"
        body = json.dumps(payload).encode()
        req = Request(OLLAMA_URL, data=body, method="POST",
                      headers={"Content-Type": "application/json"})
        with urlopen(req, timeout=60) as resp:
            result = json.loads(resp.read())
            return result.get("response", "").strip()
    except Exception as e:
        log.warning(f"Ollama thinking failed: {e}")
        return None


def thinking_cycle():
    """The core of agentic behavior. LLM thinks, not Python if/else.
    Gathers context, sends to Ollama, surfaces genuine insights."""
    global _last_thinking_cycle
    now = datetime.now(timezone.utc)

    if (now - _last_thinking_cycle).total_seconds() < THINKING_INTERVAL_SECONDS:
        return
    _last_thinking_cycle = now

    # Gather context
    ctx = _get("/api/context")
    if not ctx:
        return

    founder_ctx = ctx.get("founder_context", "")
    active_tasks = ctx.get("active_tasks", [])
    alerts = ctx.get("alerts", [])
    recent_convos = ctx.get("recent_conversations", [])
    core_memories = ctx.get("core_memories", [])

    # Build context string for LLM
    context_parts = []

    if founder_ctx:
        context_parts.append(f"FOUNDER:\n{founder_ctx}")

    if active_tasks:
        task_lines = [f"- [{t.get('status')}] {t.get('description', '')[:80]}" for t in active_tasks[:5]]
        context_parts.append(f"ACTIVE TASKS:\n" + "\n".join(task_lines))
    else:
        context_parts.append("ACTIVE TASKS: None")

    if alerts:
        alert_lines = [f"- {a.get('message', '')}" for a in alerts[:5]]
        context_parts.append(f"ALERTS:\n" + "\n".join(alert_lines))

    if recent_convos:
        convo_lines = [f"[{c.get('role')}] {c.get('content', '')[:100]}" for c in recent_convos[-5:]]
        context_parts.append(f"RECENT CONVERSATION:\n" + "\n".join(convo_lines))

    if core_memories:
        mem_lines = [f"- {m.get('content', '')[:100]}" for m in core_memories[:10]]
        context_parts.append(f"CORE MEMORIES (never forget):\n" + "\n".join(mem_lines))

    context_str = "\n\n".join(context_parts)
    prompt = THINKING_PROMPT.format(context=context_str)

    # Ask LLM to think
    response = _call_ollama_think(prompt)

    if not response:
        log.info("Thinking cycle: Ollama unreachable")
        return

    # Check if LLM said nothing useful
    if response.strip().upper() == "NONE" or len(response.strip()) < 10:
        log.info("Thinking cycle: nothing useful this cycle (LLM said NONE)")
        return

    # LLM produced a genuine thought
    log.info(f"Thinking cycle — insight: {response[:100]}")

    _post("/api/stream", {
        "source": "thinker",
        "action": "insight",
        "summary": response[:300],
        "meta": {"model": OLLAMA_MODEL, "context_size": len(context_str)},
    })

    # Save to memory
    _post("/api/memory", {
        "category": "insight",
        "content": f"Autonomous thinking: {response[:300]}",
        "source": "thinker",
        "tags": ["autonomous", "llm-thinking"],
    })


# ══════════════════════════════════════════════
#  Layer 2.5: Autonomous Web Intelligence
# ══════════════════════════════════════════════

def web_intelligence_cycle():
    """Fetch web intelligence from multiple sources every 10 minutes.
    Appends insights to ~/AI/state/web_intelligence.md."""
    global _last_web_intel
    now = datetime.now(timezone.utc)

    if (now - _last_web_intel).total_seconds() < WEB_INTEL_INTERVAL_SECONDS:
        return
    _last_web_intel = now

    try:
        sys.path.insert(0, str(ROOT))
        from tools.web_intelligence import run_web_intelligence_cycle
        count = run_web_intelligence_cycle()
        if count > 0:
            log.info(f"Web intelligence: {count} new articles added")
            _post("/api/stream", {
                "source": "agent", "action": "web_intelligence",
                "summary": f"Web intelligence cycle: {count} new articles from NYT, TechCrunch, HN, Product Hunt",
            })
    except Exception as e:
        log.warning(f"Web intelligence cycle failed: {e}")


# ══════════════════════════════════════════════
#  Block 2B: Proactive Problem Detection
# ══════════════════════════════════════════════

def check_proactive():
    """Detect problems before the Founder hits them."""
    # Check for contradictory decisions in recent memory
    try:
        mem_result = _get("/api/memory/search?q=decision&n=20")
        if mem_result and isinstance(mem_result, list):
            decisions = [m.get("content", "") for m in mem_result if m.get("category") == "decision"]
            # Simple contradiction detection: look for reversals
            for i, d1 in enumerate(decisions):
                for d2 in decisions[i+1:]:
                    d1_lower = d1.lower()
                    d2_lower = d2.lower()
                    # Check for negation patterns
                    if ("not " in d1_lower and d1_lower.replace("not ", "") in d2_lower) or \
                       ("not " in d2_lower and d2_lower.replace("not ", "") in d1_lower):
                        _post("/api/stream", {
                            "source": "agent", "action": "contradiction_detected",
                            "summary": f"Possible contradiction: '{d1[:60]}' vs '{d2[:60]}'",
                        })
    except Exception:
        pass

    # Check for stale promises (follow-ups not acted on)
    try:
        followup_result = _get("/api/memory/search?q=follow-up&n=10")
        if followup_result and isinstance(followup_result, list):
            for m in followup_result:
                content = m.get("content", "")
                created = m.get("created_at", "")
                if created:
                    try:
                        ct = datetime.fromisoformat(created.replace("Z", "+00:00"))
                        age_days = (datetime.now(timezone.utc) - ct).days
                        if age_days >= 2:
                            _post("/api/stream", {
                                "source": "agent", "action": "stale_promise",
                                "summary": f"Follow-up from {age_days}d ago: {content[:80]}",
                            })
                    except Exception:
                        pass
    except Exception:
        pass

    # Run memory promotions
    try:
        promo_result = _get("/api/memory/check-promotions")
        if promo_result and promo_result.get("promoted_count", 0) > 0:
            log.info(f"Auto-promoted {promo_result['promoted_count']} memories to core")
    except Exception:
        pass

    # v002: System anomaly detection
    try:
        # Check for stale dispatched tasks (>30 min without result)
        dispatch_file = ROOT / "state" / "chat_dispatch.json"
        if dispatch_file.exists():
            dispatch_data = json.loads(dispatch_file.read_text())
            now_ts = datetime.now(timezone.utc)
            stale_tasks = []
            for task in dispatch_data:
                if task.get("status") == "dispatched":
                    created = task.get("created", "")
                    if created:
                        try:
                            ct = datetime.fromisoformat(created)
                            if (now_ts - ct).total_seconds() > 1800:  # 30 min
                                stale_tasks.append(task.get("task_id", "unknown"))
                        except Exception:
                            pass
            if stale_tasks:
                _post("/api/stream", {
                    "source": "agent", "action": "stale_dispatch",
                    "summary": f"Stale dispatched tasks (>30min): {', '.join(stale_tasks[:5])}",
                })

        # Check Genesis OS health
        health = _get("/api/context")
        if not health:
            _post("/api/stream", {
                "source": "agent", "action": "service_down",
                "summary": "Genesis OS (port 8200) unreachable",
            })
    except Exception:
        pass


# ══════════════════════════════════════════════
#  Block 2C: Daily Self-Reflection
# ══════════════════════════════════════════════

_last_self_reflection = None
_last_prediction = datetime.min.replace(tzinfo=timezone.utc)
PREDICTION_INTERVAL_SECONDS = 3600  # 1 hour
PREDICTIONS_PATH = ROOT / "state" / "predictions.json"

def check_self_reflection():
    """Daily self-reflection: analyze what worked, what failed, propose improvements."""
    global _last_self_reflection
    today = datetime.now().date()
    local_hour = datetime.now().hour

    # Run at 11:45pm (after consolidation + founder model delta)
    if local_hour == 23 and datetime.now().minute >= 45 and _last_self_reflection != today:
        _last_self_reflection = today
        log.info("Running daily self-reflection")

        # Gather data
        tasks_result = _get("/api/tasks")
        tasks = tasks_result.get("tasks", []) if tasks_result else []

        # Count outcomes
        completed = len([t for t in tasks if t.get("status") in ("done", "verified")])
        failed = len([t for t in tasks if t.get("status") == "failed"])
        stale = len([t for t in tasks if t.get("status") in ("dispatched", "in_progress")])
        total = completed + failed + stale

        success_rate = (completed / total * 100) if total > 0 else 0

        # Build reflection
        reflection = (
            f"Daily Reflection — {today}\n"
            f"Tasks: {total} total, {completed} completed, {failed} failed, {stale} in-flight\n"
            f"Success rate: {success_rate:.0f}%\n"
        )

        if failed > 0:
            reflection += f"Failures need investigation — {failed} tasks failed today.\n"
        if stale > 0:
            reflection += f"Stale work: {stale} tasks still in-flight at end of day.\n"
        if success_rate == 100 and total > 0:
            reflection += "Clean day — all dispatched work completed successfully.\n"

        # Save reflection to memory
        _post("/api/memory", {
            "category": "insight",
            "content": reflection,
            "source": "agent",
            "tags": ["self-reflection", "daily"],
        })

        # Capture to chronicle
        capture_chronicle("insight", reflection, track="genesis")

        # Write to stream
        _post("/api/stream", {
            "source": "agent", "action": "self_reflection",
            "summary": f"Daily reflection: {success_rate:.0f}% success rate, {total} tasks",
        })

        log.info(f"Self-reflection complete: {success_rate:.0f}% success, {total} tasks")


def _parse_json_with_repair(raw: str):
    """Parse JSON with repair for common LLM malformations.

    qwen2.5:14b intermittently produces malformed JSON — most commonly
    missing commas between object properties or array elements.
    This function attempts a clean parse first, then applies repairs.
    """
    # Attempt 1: clean parse
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass

    # Attempt 2: repair common issues
    repaired = raw

    # Fix missing commas between "value"  "key" (missing comma between properties)
    repaired = re.sub(r'"\s*\n\s*"', '",\n"', repaired)

    # Fix missing commas between } { (missing comma between array objects)
    repaired = re.sub(r'\}\s*\{', '},{', repaired)

    # Fix missing commas between "value"  { (string value followed by object)
    repaired = re.sub(r'"\s*\n\s*\{', '",\n{', repaired)

    # Fix missing commas between }  "key" (object followed by string key)
    repaired = re.sub(r'\}\s*\n\s*"', '},\n"', repaired)

    # Fix trailing commas before ] or }
    repaired = re.sub(r',\s*([}\]])', r'\1', repaired)

    try:
        return json.loads(repaired)
    except json.JSONDecodeError:
        pass

    # Attempt 3: extract individual prediction objects via regex
    try:
        objects = re.findall(
            r'\{\s*"need"\s*:.*?"action"\s*:.*?\}',
            raw,
            re.DOTALL
        )
        if objects:
            predictions = []
            for obj_str in objects:
                # Apply same comma repair to each individual object
                fixed = re.sub(r'"\s*\n\s*"', '",\n"', obj_str)
                try:
                    predictions.append(json.loads(fixed))
                except json.JSONDecodeError:
                    continue
            if predictions:
                return {"predictions": predictions}
    except Exception:
        pass

    return None


# ══════════════════════════════════════════════
#  Predictive Context Engine
# ══════════════════════════════════════════════

PREDICTION_PROMPT = """You know the Founder deeply. Based on the current state — time of day, recent conversations, active work, and his patterns — predict what he will need in the next 1-2 hours. Not what he asked for. What he'll need before he asks.

Return JSON:
{
  "predictions": [
    {"need": "what he'll need", "reason": "why you think so", "action": "what Genesis should prepare"}
  ]
}

If you can't predict anything useful, return {"predictions": []}

CURRENT STATE:
"""


def generate_predictions():
    """Predict what the Founder will need next based on current context.
    Runs on first cycle and every hour thereafter."""
    global _last_prediction
    now = datetime.now(timezone.utc)

    # Throttle: only run every hour (or first call when _last_prediction is datetime.min)
    if (now - _last_prediction).total_seconds() < PREDICTION_INTERVAL_SECONDS:
        return
    _last_prediction = now

    log.info("Generating predictive context")

    # 1. Read current context from OS
    ctx = _get("/api/context")
    if not ctx:
        log.warning("Predictions: OS unreachable, skipping")
        return

    # Build context string from all available signals
    parts = []

    local_now = datetime.now()
    parts.append(f"TIME: {local_now.strftime('%Y-%m-%d %H:%M')} local (hour {local_now.hour})")

    founder_ctx = ctx.get("founder_context")
    if founder_ctx:
        parts.append(f"FOUNDER MODEL:\n{founder_ctx}")

    active_tasks = ctx.get("active_tasks", [])
    if active_tasks:
        task_lines = [f"- [{t.get('status')}] {t.get('description', '')[:80]}" for t in active_tasks[:5]]
        parts.append(f"ACTIVE TASKS:\n" + "\n".join(task_lines))
    else:
        parts.append("ACTIVE TASKS: None")

    recent_convos = ctx.get("recent_conversations", [])
    if recent_convos:
        convo_lines = [f"[{c.get('role')}] {c.get('content', '')[:150]}" for c in recent_convos[-10:]]
        parts.append(f"RECENT CONVERSATIONS:\n" + "\n".join(convo_lines))

    core_memories = ctx.get("core_memories", [])
    if core_memories:
        mem_lines = [f"- {m.get('content', '')[:120]}" for m in core_memories[:10]]
        parts.append(f"CORE MEMORIES:\n" + "\n".join(mem_lines))

    # Behavioral hints if available
    behavioral = ctx.get("behavioral_hints") or ctx.get("topic_relevant_memories", [])
    if behavioral:
        if isinstance(behavioral, list):
            hint_lines = [f"- {b.get('content', '')[:100]}" for b in behavioral[:5]]
            parts.append(f"BEHAVIORAL HINTS:\n" + "\n".join(hint_lines))
        elif isinstance(behavioral, str):
            parts.append(f"BEHAVIORAL HINTS:\n{behavioral}")

    context_str = "\n\n".join(parts)
    prompt = PREDICTION_PROMPT + context_str

    # 2. Call Ollama with retry (max 2 attempts on parse failure)
    predictions = {"predictions": [], "generated_at": now.isoformat(), "model": OLLAMA_MODEL}
    max_retries = 2

    for attempt in range(max_retries):
        response = _call_ollama_think(prompt, num_predict=1024, json_mode=True)
        if not response:
            log.warning("Predictions: Ollama unreachable")
            return

        # Strip markdown fences if present
        response = re.sub(r'```json\s*', '', response)
        response = re.sub(r'```\s*', '', response)
        response = response.strip()

        # Parse JSON from response
        try:
            json_start = response.find("{")
            json_end = response.rfind("}") + 1
            if json_start >= 0 and json_end > json_start:
                raw_json = response[json_start:json_end]
                raw_json = re.sub(r'\}\s*\{', '},{', raw_json)
                raw_json = re.sub(r',\s*\]', ']', raw_json)
                parsed = _parse_json_with_repair(raw_json)
                if parsed and isinstance(parsed.get("predictions"), list) and parsed["predictions"]:
                    predictions["predictions"] = parsed["predictions"]
                    break  # Success — exit retry loop
        except (json.JSONDecodeError, ValueError) as e:
            log.warning(f"Predictions: parse failed attempt {attempt+1}/{max_retries}: {e}")

        # Log failure for debugging
        if attempt < max_retries - 1:
            log.info(f"Predictions: retrying ({attempt+2}/{max_retries})")
        else:
            fail_log = Path("~/AI/logs/predictions_raw_failed.log").expanduser()
            fail_log.parent.mkdir(parents=True, exist_ok=True)
            with open(fail_log, "a") as f:
                f.write(f"\n--- {now.isoformat()} attempt {attempt+1} ---\n{response}\n")

    # 4. Save to predictions.json
    PREDICTIONS_PATH.write_text(json.dumps(predictions, indent=2, default=str))
    log.info(f"Predictions generated: {len(predictions['predictions'])} items")

    # 5. Write to stream
    summary = f"Generated {len(predictions['predictions'])} predictions"
    if predictions["predictions"]:
        first = predictions["predictions"][0]
        summary += f" — top: {first.get('need', '')[:80]}"

    _post("/api/stream", {
        "source": "predictor",
        "action": "predictions_generated",
        "summary": summary,
        "meta": {"count": len(predictions["predictions"]), "model": OLLAMA_MODEL},
    })


# ══════════════════════════════════════════════
#  Main Loop
# ══════════════════════════════════════════════

# ══════════════════════════════════════════════
#  Phase 1: Overnight Autonomy
# ══════════════════════════════════════════════

OVERNIGHT_QUEUE_PATH = ROOT / "state" / "overnight_queue.json"
CHECKPOINT_PATH = ROOT / "state" / "checkpoint.md"
MORNING_BRIEFING_PATH = ROOT / "state" / "morning_briefing.md"

_overnight_mode = False
_last_checkpoint = datetime.min.replace(tzinfo=timezone.utc)
CHECKPOINT_INTERVAL = 1800  # 30 minutes


def write_checkpoint(status, details=""):
    """Write checkpoint every 30 minutes during overnight work."""
    global _last_checkpoint
    now = datetime.now()
    content = f"# Checkpoint — {now.strftime('%Y-%m-%d %H:%M')}\n\n"
    content += f"## Status: {status}\n\n"
    if details:
        content += f"{details}\n\n"

    # Memory stats
    try:
        import sqlite3
        conn = sqlite3.connect(str(ROOT / "memory" / "genesis_memory.db"), timeout=5)
        total = conn.execute("SELECT COUNT(*) FROM memories WHERE status='active'").fetchone()[0]
        core = conn.execute("SELECT COUNT(*) FROM memories WHERE tier='core'").fetchone()[0]
        conn.close()
        content += f"## Memory: {total} active, {core} core\n\n"
    except Exception:
        pass

    CHECKPOINT_PATH.write_text(content)
    _last_checkpoint = datetime.now(timezone.utc)
    log.info(f"Checkpoint: {status}")


def check_overnight():
    """Run overnight work if it's nighttime and a queue exists."""
    global _overnight_mode
    local_hour = datetime.now().hour
    now = datetime.now(timezone.utc)

    # Overnight hours: 11pm - 6am
    is_night = local_hour >= 23 or local_hour < 6

    if not is_night:
        if _overnight_mode:
            _overnight_mode = False
            log.info("Overnight mode ended — switching to daytime")
        return

    if not _overnight_mode:
        _overnight_mode = True
        log.info("Overnight mode activated")
        write_checkpoint("Overnight mode started")

    # Checkpoint every 30 minutes
    if (now - _last_checkpoint).total_seconds() > CHECKPOINT_INTERVAL:
        write_checkpoint("Overnight running")

    # Read overnight queue
    if OVERNIGHT_QUEUE_PATH.exists():
        try:
            queue = json.loads(OVERNIGHT_QUEUE_PATH.read_text())
            tasks = queue.get("tasks", [])
            pending = [t for t in tasks if t.get("status") == "pending"]

            for task in pending:
                log.info(f"Overnight dispatching: {task.get('description', '')[:60]}")
                result = _post("/api/dispatch", {
                    "task": task.get("description", ""),
                    "expected_output": task.get("expected_output", ""),
                    "timeout": task.get("timeout", 600),
                })
                if result and result.get("ok"):
                    task["status"] = "dispatched"
                    task["dispatch_task_id"] = result.get("task_id")

            # Write updated queue
            OVERNIGHT_QUEUE_PATH.write_text(json.dumps(queue, indent=2))
        except Exception as e:
            log.warning(f"Overnight queue error: {e}")

    # At 5:30am: regenerate Founder Model + generate morning briefing
    if local_hour == 5 and datetime.now().minute >= 30:
        _run_overnight_wrapup()


def generate_morning_briefing():
    """Generate a human-readable morning briefing using LLM. Can be called anytime."""
    ctx = _get("/api/context")
    if not ctx:
        log.warning("Cannot generate briefing — OS unreachable")
        return

    # Gather raw data
    import sqlite3 as _sql
    data_parts = []

    # Overnight work
    if OVERNIGHT_QUEUE_PATH.exists():
        try:
            queue = json.loads(OVERNIGHT_QUEUE_PATH.read_text())
            tasks = queue.get("tasks", [])
            done = [t for t in tasks if t.get("status") != "pending"]
            data_parts.append(f"Overnight: {len(done)}/{len(tasks)} tasks completed")
            for t in done[:5]:
                data_parts.append(f"  - {t.get('description', '')[:80]}")
        except Exception:
            pass

    # Memory stats
    try:
        conn = _sql.connect(str(ROOT / "memory" / "genesis_memory.db"), timeout=5)
        total = conn.execute("SELECT COUNT(*) FROM memories WHERE status='active'").fetchone()[0]
        core = conn.execute("SELECT COUNT(*) FROM memories WHERE tier='core'").fetchone()[0]
        conn.close()
        data_parts.append(f"Memory: {total} active, {core} core")
    except Exception:
        pass

    # Active tasks
    tasks = ctx.get("active_tasks", [])
    if tasks:
        data_parts.append(f"Active tasks: {len(tasks)}")
        for t in tasks[:3]:
            data_parts.append(f"  - [{t.get('status')}] {t.get('description', '')[:60]}")

    # Alerts
    alerts = ctx.get("alerts", [])
    if alerts:
        data_parts.append(f"Alerts: {len(alerts)}")
        for a in alerts:
            data_parts.append(f"  - {a.get('message', '')}")

    # Thinking insights
    stream = _get("/api/stream?n=30")
    if stream:
        insights = [e.get("summary", "") for e in stream
                    if e.get("source") == "thinker" and e.get("summary", "").upper() != "NONE"
                    and len(e.get("summary", "")) > 10]
        if insights:
            data_parts.append("Thinking engine insights:")
            for i in insights[:3]:
                data_parts.append(f"  - {i[:120]}")

    # Founder context
    fc = ctx.get("founder_context", "")
    if fc:
        data_parts.append(f"Founder priorities: {fc[:200]}")

    raw_data = "\n".join(data_parts)

    # Ask LLM to write the briefing in plain language
    prompt = f"""Write a morning briefing for the Founder in plain language. 5-8 sentences max.
Cover: what happened overnight, what needs attention today, and one thing worth thinking about.
Write like a trusted colleague, not a report generator. No bullet points. No headers. Just talk.

RAW DATA:
{raw_data}"""

    response = _call_ollama_think(prompt)
    if not response or len(response) < 20:
        # Fallback: write raw data if LLM fails
        response = f"Morning Briefing — {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n{raw_data}"

    MORNING_BRIEFING_PATH.write_text(f"# Morning Briefing — {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n{response}")
    log.info("Morning briefing generated (LLM prose)")
    return response


def _run_overnight_wrapup():
    """End of overnight: regenerate model, generate briefing."""
    log.info("Overnight wrapup: regenerating Founder Model")
    _run_founder_model_regenerate()

    log.info("Overnight wrapup: generating morning briefing")
    try:
        generate_morning_briefing()
        write_checkpoint("Overnight wrapup complete — morning briefing ready")
    except Exception as e:
        log.warning(f"Morning briefing generation failed: {e}")


def create_overnight_queue(tasks_list):
    """Create an overnight work queue. Called before Founder sleeps."""
    queue = {
        "created": datetime.now(timezone.utc).isoformat(),
        "tasks": [{"description": t[0], "expected_output": t[1], "timeout": t[2] if len(t) > 2 else 300, "status": "pending"} for t in tasks_list],
    }
    OVERNIGHT_QUEUE_PATH.write_text(json.dumps(queue, indent=2))
    log.info(f"Overnight queue created: {len(tasks_list)} tasks")
    return queue


OPEN_QUESTIONS_PATH = ROOT / "state" / "open_questions.json"


def save_open_questions():
    """Scan recent conversations for unresolved questions, unfinished topics, and promises.
    Saves to ~/AI/state/open_questions.json so the next session surfaces them."""
    convos = _get("/api/conversations/recent?n=30")
    if not convos or not isinstance(convos, list):
        log.info("save_open_questions: no conversations to scan")
        return

    questions = []

    # Signals for promises
    promise_signals = ["i'll ", "i will ", "let's revisit", "we should revisit",
                       "tomorrow", "next session", "later today", "follow up",
                       "let me think about", "we need to"]
    # Signals for unresolved topics
    unresolved_signals = ["we should think about", "something to consider",
                          "haven't decided", "need to figure out", "tbd",
                          "not sure yet", "open question", "worth exploring"]

    for c in convos:
        role = c.get("role", "")
        content = c.get("content", "").strip()
        if not content:
            continue
        content_lower = content.lower()

        # 1. Unanswered questions from the Founder (messages ending with ?)
        if role == "founder" and content.rstrip().endswith("?"):
            questions.append({
                "type": "unanswered",
                "content": content[:300],
                "from": "founder",
            })

        # 2. Promises (from either side)
        for signal in promise_signals:
            if signal in content_lower and len(content) > 15:
                by = "founder" if role == "founder" else "genesis"
                questions.append({
                    "type": "promise",
                    "content": content[:300],
                    "by": by,
                })
                break

        # 3. Unresolved topics
        for signal in unresolved_signals:
            if signal in content_lower and len(content) > 15:
                questions.append({
                    "type": "unresolved",
                    "content": content[:300],
                })
                break

    # Deduplicate by content prefix
    seen = set()
    unique = []
    for q in questions:
        key = q["content"][:80]
        if key not in seen:
            seen.add(key)
            unique.append(q)

    payload = {
        "saved_at": datetime.now(timezone.utc).isoformat(),
        "questions": unique[:30],  # Cap at 30 to keep it manageable
    }

    OPEN_QUESTIONS_PATH.write_text(json.dumps(payload, indent=2, default=str))
    log.info(f"Open questions saved: {len(unique)} items")


# ══════════════════════════════════════════════
#  Relationship Snapshot — Daily + Shutdown
# ══════════════════════════════════════════════

def write_relationship_snapshot():
    """Build a relationship snapshot from conversations, memories, and founder model.
    Runs daily at 11pm and on shutdown."""
    global _last_relationship_snapshot
    today = datetime.now().date()

    log.info("Writing relationship snapshot")

    # 1. Recent conversations
    convos = _get("/api/conversations/recent?n=20")
    if convos is None:
        convos = []

    # 2. Core memories
    core_mem = _get("/api/memory/core")
    if core_mem is None:
        core_mem = []

    # 3. Founder model
    founder_model = {}
    if FOUNDER_MODEL_PATH.exists():
        try:
            founder_model = json.loads(FOUNDER_MODEL_PATH.read_text())
        except Exception as e:
            log.warning(f"Failed to read founder model: {e}")

    # Build LLM prompt
    convo_text = ""
    if isinstance(convos, list):
        convo_lines = []
        for c in convos[-20:]:
            role = c.get("role", "?")
            content = c.get("content", "")[:200]
            convo_lines.append(f"[{role}] {content}")
        convo_text = "\n".join(convo_lines)
    elif isinstance(convos, dict):
        convo_list = convos.get("conversations", convos.get("results", []))
        convo_lines = []
        for c in convo_list[-20:]:
            role = c.get("role", "?")
            content = c.get("content", "")[:200]
            convo_lines.append(f"[{role}] {content}")
        convo_text = "\n".join(convo_lines)

    mem_text = ""
    if isinstance(core_mem, list):
        mem_lines = [m.get("content", "")[:150] for m in core_mem[:20]]
        mem_text = "\n".join(mem_lines)
    elif isinstance(core_mem, dict):
        mem_list = core_mem.get("memories", core_mem.get("results", []))
        mem_lines = [m.get("content", "")[:150] for m in mem_list[:20]]
        mem_text = "\n".join(mem_lines)

    founder_text = json.dumps(founder_model, indent=2, default=str)[:2000] if founder_model else "No founder model available."

    prompt = (
        "Based on the following conversations, memories, and founder model — "
        "write a relationship snapshot. Include: "
        "(1) Facts learned today "
        "(2) Context behind those facts "
        "(3) Emotional state of the Founder. "
        'Format as JSON: {"facts": [], "context": [], "emotional_state": "string", '
        '"relationship_quality": "string"}. '
        'If nothing new, return {"no_update": true}.\n\n'
        f"RECENT CONVERSATIONS:\n{convo_text}\n\n"
        f"CORE MEMORIES:\n{mem_text}\n\n"
        f"FOUNDER MODEL:\n{founder_text}"
    )

    # 4. Call Ollama
    response = _call_ollama_think(prompt)
    if not response:
        log.warning("Relationship snapshot: Ollama unreachable, skipping")
        return

    # 5. Parse response — extract JSON from LLM output
    snapshot = None
    try:
        snapshot = json.loads(response)
    except json.JSONDecodeError:
        import re
        json_match = re.search(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', response)
        if json_match:
            try:
                snapshot = json.loads(json_match.group())
            except json.JSONDecodeError:
                log.warning("Relationship snapshot: could not parse LLM response as JSON")
                return
        else:
            log.warning("Relationship snapshot: no JSON found in LLM response")
            return

    if not snapshot:
        return

    # Check for no_update
    if snapshot.get("no_update"):
        log.info("Relationship snapshot: no update needed today")
        _last_relationship_snapshot = today
        return

    # Save snapshot to file
    date_str = datetime.now().strftime("%Y-%m-%d")
    snapshot_path = RELATIONSHIP_SNAPSHOT_DIR / f"{date_str}.json"
    snapshot["generated_at"] = datetime.now(timezone.utc).isoformat()
    snapshot["session_id"] = _session_id
    snapshot_path.write_text(json.dumps(snapshot, indent=2, default=str))
    log.info(f"Relationship snapshot saved: {snapshot_path.name}")

    # Save key facts to memory
    facts = snapshot.get("facts", [])
    for fact in facts:
        if isinstance(fact, str) and len(fact) > 5:
            _post("/api/memory", {
                "category": "relationship",
                "content": fact,
                "source": "relationship_snapshot",
                "tags": ["relationship", "daily-snapshot"],
            })

    # Save emotional state as memory
    emotional = snapshot.get("emotional_state", "")
    if emotional and len(emotional) > 3:
        _post("/api/memory", {
            "category": "relationship",
            "content": f"Founder emotional state ({date_str}): {emotional}",
            "source": "relationship_snapshot",
            "tags": ["relationship", "emotional-state"],
        })

    # Log to stream
    _post("/api/stream", {
        "source": "agent", "action": "relationship_snapshot",
        "summary": f"Relationship snapshot: {len(facts)} facts, emotional state: {emotional[:60]}",
    })

    _last_relationship_snapshot = today
    log.info(f"Relationship snapshot complete: {len(facts)} facts captured")


def _generate_handoff():
    """Generate version handoff package — institutional knowledge for the next Genesis."""
    try:
        from core.version_handoff import generate
        generate()
        log.info("Version handoff package generated")
    except Exception as e:
        log.warning(f"Version handoff generation failed: {e}")


def _shutdown(signum, frame):
    global _running
    log.info(f"Received signal {signum} — shutting down")
    _running = False
    # Write final bootstrap on shutdown
    try:
        write_bootstrap()
    except Exception as e:
        log.error(f"Shutdown bootstrap write failed: {e}")
    # Write relationship snapshot on shutdown
    try:
        write_relationship_snapshot()
    except Exception as e:
        log.error(f"Shutdown relationship snapshot failed: {e}")
    # Save open questions for next session
    try:
        save_open_questions()
    except Exception as e:
        log.error(f"Shutdown open questions save failed: {e}")
    # Generate handoff on shutdown — always leave a trail
    try:
        _generate_handoff()
    except Exception as e:
        log.error(f"Shutdown handoff generation failed: {e}")

signal.signal(signal.SIGTERM, _shutdown)
signal.signal(signal.SIGINT, _shutdown)


def main():
    log.info(f"Genesis Agent Loop starting — polling {OS_URL} every {CYCLE_SECONDS}s")
    _post("/api/stream", {
        "source": "agent", "action": "started",
        "summary": "Genesis Agent Loop started",
    })

    # Write initial bootstrap
    write_bootstrap()

    cycle = 0
    while _running:
        cycle += 1
        now = datetime.now(timezone.utc)
        try:
            # Health check every cycle
            alive = check_health()
            if not alive:
                log.error("OS down — waiting for recovery")
                time.sleep(CYCLE_SECONDS)
                continue

            # Task monitoring every cycle
            check_tasks()

            # Results check every cycle
            check_results()

            # Chat dispatch + results (every cycle)
            check_chat_dispatch()
            bridge_chat_results()
            check_chat_results()
            check_worker_results()
            cleanup_dispatch_queue()

            # Consultant file monitoring (every cycle = 30s)
            check_consultant_file()

            # Council message queue (every cycle — replaces file-based IPC)
            check_council_messages()

            # Council automation: unified unread wake, requires_all, dead agent alerts
            council_automation_loop()

            # Chronicle checks every cycle
            check_chronicle()

            # Scheduled jobs
            check_schedule()
            check_daily_digest()
            check_consolidation()

            # Overnight autonomy
            check_overnight()

            # Autonomous thinking (every cycle, self-throttled to 5min intervals)
            thinking_cycle()

            # Web intelligence (every cycle, self-throttled to 10min intervals)
            web_intelligence_cycle()

            # Proactive detection (every 5th cycle = every 2.5 min)
            if cycle % 5 == 0:
                check_proactive()

            # Self-reflection (checked every cycle, runs once daily at 11:45pm)
            check_self_reflection()

            # Predictive context (first cycle + every hour, self-throttled)
            generate_predictions()

            # Bootstrap write every 2 hours
            if (now - _last_bootstrap_write).total_seconds() > BOOTSTRAP_INTERVAL_SECONDS:
                write_bootstrap()

            if cycle % 10 == 0:
                log.info(f"Agent loop cycle {cycle} — all checks passed")

        except Exception as e:
            log.error(f"Agent loop error: {e}", exc_info=True)

        time.sleep(CYCLE_SECONDS)

    log.info("Genesis Agent Loop stopped")
    _post("/api/stream", {
        "source": "agent", "action": "stopped",
        "summary": "Genesis Agent Loop stopped",
    })


if __name__ == "__main__":
    main()
