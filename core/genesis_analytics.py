"""
Genesis Analytics — Daily batch analytics from events.db.
The beginning of the Learn capability.

Reads events, computes metrics, writes to analytics.db.
Output feeds into awareness.md and daemon reports.

Usage:
    from core.genesis_analytics import run_analytics, get_latest_metrics

    # Run daily batch (called by daemon)
    metrics = run_analytics()

    # Get latest metrics for system prompt
    summary = get_latest_metrics()
"""

import json
import sqlite3
import logging
from datetime import datetime, timezone, timedelta
from pathlib import Path

logger = logging.getLogger("genesis.analytics")

ROOT = Path.home() / "AI"
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
EVENTS_DB = DATA_DIR / "events.db"
ANALYTICS_DB = DATA_DIR / "analytics.db"
AWARENESS_PATH = ROOT / "state" / "awareness.md"


def _init_analytics_db():
    conn = sqlite3.connect(str(ANALYTICS_DB))
    conn.execute("""
        CREATE TABLE IF NOT EXISTS daily_metrics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            computed_at TEXT NOT NULL,
            metrics TEXT NOT NULL
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_dm_date ON daily_metrics(date)")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS insights (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            insight_type TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()


_init_analytics_db()


def _query_events(sql: str, params: tuple = ()) -> list:
    """Query events.db safely."""
    if not EVENTS_DB.exists():
        return []
    conn = sqlite3.connect(str(EVENTS_DB))
    conn.row_factory = sqlite3.Row
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def run_analytics(hours: int = 24) -> dict:
    """
    Run analytics batch over the last N hours of events.
    Returns computed metrics dict and saves to analytics.db.
    """
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    # Task metrics
    dispatched = _query_events(
        "SELECT COUNT(*) as c FROM events WHERE event_type='task.dispatched' AND timestamp > ?", (cutoff,))
    completed = _query_events(
        "SELECT COUNT(*) as c FROM events WHERE event_type='task.completed' AND timestamp > ?", (cutoff,))
    failed = _query_events(
        "SELECT COUNT(*) as c FROM events WHERE event_type='task.failed' AND timestamp > ?", (cutoff,))
    timeouts = _query_events(
        "SELECT COUNT(*) as c FROM events WHERE event_type='task.timeout' AND timestamp > ?", (cutoff,))

    task_dispatched = dispatched[0]["c"] if dispatched else 0
    task_completed = completed[0]["c"] if completed else 0
    task_failed = failed[0]["c"] if failed else 0
    task_timeout = timeouts[0]["c"] if timeouts else 0
    task_total = task_completed + task_failed + task_timeout
    task_success_rate = round(task_completed / task_total, 2) if task_total > 0 else 0

    # Conversation metrics
    conv_founder = _query_events(
        "SELECT COUNT(*) as c FROM events WHERE event_type='conversation.message' AND actor='founder' AND timestamp > ?",
        (cutoff,))
    conv_genesis = _query_events(
        "SELECT COUNT(*) as c FROM events WHERE event_type='conversation.message' AND actor='genesis' AND timestamp > ?",
        (cutoff,))
    founder_messages = conv_founder[0]["c"] if conv_founder else 0
    genesis_messages = conv_genesis[0]["c"] if conv_genesis else 0

    # Research metrics
    research_started = _query_events(
        "SELECT COUNT(*) as c FROM events WHERE event_type='research.started' AND timestamp > ?", (cutoff,))
    research_completed = _query_events(
        "SELECT COUNT(*) as c FROM events WHERE event_type='research.completed' AND timestamp > ?", (cutoff,))
    research_findings = _query_events(
        "SELECT COUNT(*) as c FROM events WHERE event_type='research.finding' AND timestamp > ?", (cutoff,))

    research_count = research_completed[0]["c"] if research_completed else 0
    findings_count = research_findings[0]["c"] if research_findings else 0

    # Research quality (average from completed research events)
    quality_rows = _query_events(
        "SELECT payload FROM events WHERE event_type='research.completed' AND timestamp > ?", (cutoff,))
    quality_scores = []
    for row in quality_rows:
        try:
            payload = json.loads(row["payload"]) if isinstance(row["payload"], str) else row["payload"]
            qs = payload.get("quality_score", 0)
            if qs:
                quality_scores.append(qs)
        except Exception:
            pass
    avg_research_quality = round(sum(quality_scores) / len(quality_scores), 2) if quality_scores else 0

    # System metrics
    errors = _query_events(
        "SELECT COUNT(*) as c FROM events WHERE event_type='system.error' AND timestamp > ?", (cutoff,))
    startups = _query_events(
        "SELECT COUNT(*) as c FROM events WHERE event_type='system.startup' AND timestamp > ?", (cutoff,))
    error_count = errors[0]["c"] if errors else 0
    startup_count = startups[0]["c"] if startups else 0

    # Total events
    total = _query_events(
        "SELECT COUNT(*) as c FROM events WHERE timestamp > ?", (cutoff,))
    total_events = total[0]["c"] if total else 0

    # Task timeout patterns (which descriptions timeout most)
    timeout_patterns = _query_events(
        "SELECT payload FROM events WHERE event_type='task.timeout' AND timestamp > ?", (cutoff,))
    timeout_descs = []
    for row in timeout_patterns:
        try:
            payload = json.loads(row["payload"]) if isinstance(row["payload"], str) else row["payload"]
            desc = payload.get("description", "")[:60]
            if desc:
                timeout_descs.append(desc)
        except Exception:
            pass

    metrics = {
        "period_hours": hours,
        "date": today,
        "tasks": {
            "dispatched": task_dispatched,
            "completed": task_completed,
            "failed": task_failed,
            "timeout": task_timeout,
            "success_rate": task_success_rate,
        },
        "conversations": {
            "founder_messages": founder_messages,
            "genesis_messages": genesis_messages,
            "total": founder_messages + genesis_messages,
        },
        "research": {
            "reports_completed": research_count,
            "total_findings": findings_count,
            "avg_quality_score": avg_research_quality,
        },
        "system": {
            "total_events": total_events,
            "errors": error_count,
            "restarts": startup_count,
        },
        "timeout_patterns": timeout_descs[:5],
    }

    # Save to analytics.db
    conn = sqlite3.connect(str(ANALYTICS_DB))
    conn.execute(
        "INSERT INTO daily_metrics (date, computed_at, metrics) VALUES (?, ?, ?)",
        (today, datetime.now(timezone.utc).isoformat(), json.dumps(metrics, ensure_ascii=False))
    )
    conn.commit()
    conn.close()

    logger.info(f"[analytics] Computed: tasks={task_total} (success={task_success_rate:.0%}), "
                f"conversations={founder_messages + genesis_messages}, research={research_count}, "
                f"events={total_events}")

    return metrics


def get_latest_metrics() -> dict:
    """Get the most recent analytics metrics."""
    if not ANALYTICS_DB.exists():
        return {}
    conn = sqlite3.connect(str(ANALYTICS_DB))
    row = conn.execute(
        "SELECT metrics FROM daily_metrics ORDER BY computed_at DESC LIMIT 1"
    ).fetchone()
    conn.close()
    if row:
        return json.loads(row[0])
    return {}


def format_metrics_for_awareness(metrics: dict) -> str:
    """Format metrics as a section for awareness.md."""
    if not metrics:
        return ""

    tasks = metrics.get("tasks", {})
    convos = metrics.get("conversations", {})
    research = metrics.get("research", {})
    system = metrics.get("system", {})

    lines = [
        f"## System Performance (last {metrics.get('period_hours', 24)}h)",
        f"Tasks: {tasks.get('completed', 0)} completed, {tasks.get('failed', 0)} failed, "
        f"{tasks.get('timeout', 0)} timeout — success rate {tasks.get('success_rate', 0):.0%}",
        f"Conversations: {convos.get('founder_messages', 0)} founder, {convos.get('genesis_messages', 0)} genesis",
        f"Research: {research.get('reports_completed', 0)} reports, {research.get('total_findings', 0)} findings, "
        f"avg quality {research.get('avg_quality_score', 0):.0%}",
        f"System: {system.get('total_events', 0)} events, {system.get('errors', 0)} errors, "
        f"{system.get('restarts', 0)} restarts",
    ]

    timeout_patterns = metrics.get("timeout_patterns", [])
    if timeout_patterns:
        lines.append(f"Timeout patterns: {', '.join(timeout_patterns[:3])}")

    return "\n".join(lines)


def inject_into_awareness(metrics: dict):
    """Update awareness.md with latest analytics section."""
    if not metrics or not AWARENESS_PATH.exists():
        return

    section = format_metrics_for_awareness(metrics)
    if not section:
        return

    content = AWARENESS_PATH.read_text()

    # Replace existing System Performance section or append
    marker_start = "## System Performance"
    if marker_start in content:
        # Find the section and replace it
        start_idx = content.index(marker_start)
        # Find next ## header or end of file
        next_section = content.find("\n## ", start_idx + len(marker_start))
        if next_section == -1:
            content = content[:start_idx] + section + "\n"
        else:
            content = content[:start_idx] + section + "\n\n" + content[next_section + 1:]
    else:
        content = content.rstrip() + "\n\n" + section + "\n"

    AWARENESS_PATH.write_text(content)
    logger.info("[analytics] Updated awareness.md with System Performance section")
