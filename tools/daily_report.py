#!/usr/bin/env python3
"""Genesis AOS Daily Report Generator.

Generates a markdown report at ~/AI/state/daily_report.md with:
- Completed Tasks
- Active Tasks
- Recent Memories
- System Health
"""

import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

# Telegram notification config
TELEGRAM_FOUNDER_CHAT_ID = "7648927766"

sys.path.insert(0, str(Path.home() / "AI"))
from tools.nytimes_tech import fetch_nyt_insights, format_markdown as nyt_format_markdown

AI_DIR = Path.home() / "AI"
TASKS_PATH = AI_DIR / "state" / "tasks.json"
MEMORY_DB = AI_DIR / "memory" / "genesis_memory.db"
REPORT_PATH = AI_DIR / "state" / "daily_report.md"
REMINDERS_PATH = AI_DIR / "state" / "daily_reminders.json"
API_BASE = "http://localhost:8200"


def fetch_api_context():
    """Fetch system context from the Genesis OS API. Returns dict or None."""
    try:
        resp = requests.get(f"{API_BASE}/api/context", timeout=5)
        resp.raise_for_status()
        return resp.json()
    except (requests.RequestException, ValueError):
        return None


def check_api_health():
    """Check whether localhost:8200 is reachable. Returns True/False."""
    try:
        resp = requests.get(f"{API_BASE}/api/context", timeout=5)
        return resp.status_code == 200
    except requests.RequestException:
        return False


def load_tasks():
    """Load tasks from tasks.json. Returns list of task dicts."""
    if not TASKS_PATH.exists():
        return []
    try:
        data = json.loads(TASKS_PATH.read_text())
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            return data.get("tasks", [])
        return []
    except (json.JSONDecodeError, OSError):
        return []


def filter_tasks(tasks, statuses):
    """Filter tasks by status values."""
    return [t for t in tasks if t.get("status") in statuses]


def get_stale_tasks(tasks, days=5):
    """Return tasks with no status change in more than `days` days."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    stale = []
    for t in tasks:
        ts = t.get("result_time") or t.get("created")
        if not ts:
            continue
        try:
            task_time = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            if task_time < cutoff:
                stale.append(t)
        except (ValueError, TypeError):
            continue
    return stale


def get_recent_memories(limit=10):
    """Read last N memory entries from genesis_memory.db via SQLite."""
    if not MEMORY_DB.exists():
        return []
    try:
        conn = sqlite3.connect(str(MEMORY_DB))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        # Try common table names
        cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
        tables = [row[0] for row in cursor.fetchall()]
        memories = []
        # Look for the main memories table
        target_table = None
        for candidate in ["memories", "memory", "entries", "knowledge"]:
            if candidate in tables:
                target_table = candidate
                break
        if not target_table and tables:
            # Use first non-FTS table
            for t in tables:
                if not t.endswith("_fts") and not t.startswith("sqlite_"):
                    target_table = t
                    break
        if target_table:
            cursor.execute(
                f"SELECT * FROM {target_table} ORDER BY rowid DESC LIMIT ?",
                (limit,),
            )
            rows = cursor.fetchall()
            for row in rows:
                memories.append(dict(row))
        conn.close()
        return memories
    except (sqlite3.Error, OSError):
        return []


def get_disk_usage():
    """Get disk usage of ~/AI/ directory."""
    try:
        result = subprocess.run(
            ["du", "-sh", str(AI_DIR)],
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode == 0:
            return result.stdout.strip().split("\t")[0]
    except (subprocess.SubprocessError, OSError):
        pass
    # Fallback: use shutil
    total, used, free = shutil.disk_usage(str(AI_DIR))
    return f"{used / (1024 * 1024):.1f}M (disk partition)"


def format_task_row(task):
    """Format a single task as a markdown table row."""
    tid = task.get("task_id", "?")
    desc = task.get("description", "No description")[:80]
    status = task.get("status", "?")
    created = task.get("created", "?")[:10] if task.get("created") else "?"
    return f"| {tid} | {desc} | {status} | {created} |"


def format_memory_entry(mem):
    """Format a single memory entry as a markdown item."""
    parts = []
    for key in ["content", "text", "summary", "description", "key", "value"]:
        if key in mem and mem[key]:
            parts.append(str(mem[key])[:120])
            break
    if not parts:
        parts.append(str(dict(list(mem.items())[:3]))[:120])
    timestamp = ""
    for key in ["created_at", "timestamp", "created", "updated_at"]:
        if key in mem and mem[key]:
            timestamp = f" ({str(mem[key])[:19]})"
            break
    return f"- {parts[0]}{timestamp}"


def load_reminders():
    """Load daily reminders and overnight dispatch results for today."""
    if not REMINDERS_PATH.exists():
        return [], []
    try:
        data = json.loads(REMINDERS_PATH.read_text())
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        reminders = [r for r in data.get("reminders", []) if r.get("date", "") <= today]
        overnight = data.get("overnight_dispatch_results", [])
        return reminders, overnight
    except (json.JSONDecodeError, OSError):
        return [], []


def generate_report():
    """Generate the full daily report and write to disk."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    # Fetch data
    api_context = fetch_api_context()
    tasks = load_tasks()
    if api_context and "tasks" in api_context:
        api_tasks = api_context.get("tasks", [])
        if isinstance(api_tasks, list) and api_tasks:
            tasks = api_tasks

    completed = filter_tasks(tasks, {"done", "verified"})
    active = filter_tasks(tasks, {"dispatched", "in_progress", "created"})
    memories = get_recent_memories(10)
    api_up = check_api_health()
    stale = get_stale_tasks(tasks)
    disk = get_disk_usage()

    reminders, overnight_dispatches = load_reminders()

    # Build report
    lines = [
        f"# Genesis AOS Daily Report",
        f"Generated: {now}",
        "",
    ]

    # Founder Reminders (top of report for visibility)
    if reminders:
        lines.append("## ⚡ Founder Reminders")
        lines.append("")
        for r in reminders:
            priority = r.get("priority", "normal").upper()
            lines.append(f"- **[{priority}]** {r.get('title', 'Reminder')}: {r.get('body', '')}")
        lines.append("")

    # Overnight Dispatch Results
    if overnight_dispatches:
        done = [d for d in overnight_dispatches if d.get("status") == "done"]
        failed = [d for d in overnight_dispatches if d.get("status") == "failed"]
        lines.append("## Overnight Dispatch Results")
        lines.append("")
        if done:
            lines.append(f"**{len(done)} completed:**")
            lines.append("")
            for d in done:
                lines.append(f"- `{d['task_id']}`: {d.get('summary', 'No summary')}")
            lines.append("")
        if failed:
            lines.append(f"**{len(failed)} failed:**")
            lines.append("")
            for d in failed:
                lines.append(f"- `{d['task_id']}`: {d.get('summary', 'No summary')}")
            lines.append("")

    lines.append("## Completed Tasks")
    lines.append("")

    if completed:
        lines.append("| Task ID | Description | Status | Created |")
        lines.append("|---------|-------------|--------|---------|")
        for t in completed:
            lines.append(format_task_row(t))
    else:
        lines.append("No completed tasks found.")
    lines.append("")

    lines.append("## Active Tasks")
    lines.append("")
    if active:
        lines.append("| Task ID | Description | Status | Created |")
        lines.append("|---------|-------------|--------|---------|")
        for t in active:
            lines.append(format_task_row(t))
    else:
        lines.append("No active tasks found.")
    lines.append("")

    lines.append("## Recent Memories")
    lines.append("")
    if memories:
        for mem in memories:
            lines.append(format_memory_entry(mem))
    else:
        lines.append("No recent memory entries found (DB missing or empty).")
    lines.append("")

    lines.append("## System Health")
    lines.append("")
    lines.append(f"- **API Status (localhost:8200):** {'UP' if api_up else 'DOWN'}")
    lines.append(f"- **Stale Tasks (>5 days):** {len(stale)}")
    if stale:
        for t in stale:
            lines.append(f"  - {t.get('task_id', '?')}: {t.get('description', '')[:60]}")
    lines.append(f"- **Disk Usage (~/AI/):** {disk}")
    lines.append("")

    # NYTimes Tech Intelligence
    nyt_articles = fetch_nyt_insights()
    lines.append(nyt_format_markdown(nyt_articles))
    lines.append("")

    report = "\n".join(lines)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report)
    return str(REPORT_PATH)


def get_telegram_bot_token():
    """Read Telegram bot token. Checks Claude channel config first, then .env."""
    # Primary: Claude Code's Telegram channel .env (active bot)
    channel_env = Path.home() / ".claude" / "channels" / "telegram" / ".env"
    if channel_env.exists():
        for line in channel_env.read_text().splitlines():
            if line.startswith("TELEGRAM_BOT_TOKEN="):
                return line.split("=", 1)[1].strip()
    # Fallback: Genesis .env
    env_path = AI_DIR / ".env"
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            if line.startswith("TELEGRAM_BOT_TOKEN="):
                return line.split("=", 1)[1].strip()
    return os.environ.get("TELEGRAM_BOT_TOKEN", "")


def build_telegram_summary(report_text):
    """Extract key points from the full report for a concise Telegram message.
    Uses HTML parse mode for reliable formatting."""
    lines = report_text.split("\n")
    summary_parts = ["☀️ <b>Genesis Daily Report</b>\n"]

    # Extract reminders
    in_reminders = False
    for line in lines:
        if "Founder Reminders" in line:
            in_reminders = True
            continue
        if in_reminders:
            if line.startswith("## "):
                break
            if line.strip().startswith("- "):
                # Strip markdown bold markers
                clean = line.strip().lstrip("- ").replace("**", "")
                summary_parts.append(f"⚡ {clean}")

    # Count tasks
    completed_count = report_text.count("| done |") + report_text.count("| verified |")
    active_count = report_text.count("| in_progress |") + report_text.count("| dispatched |") + report_text.count("| created |")

    summary_parts.append(f"\n📊 <b>Tasks:</b> {completed_count} completed, {active_count} active")

    # Overnight results
    overnight_done = 0
    overnight_failed = 0
    m_done = re.search(r"\*\*(\d+) completed:\*\*", report_text)
    m_fail = re.search(r"\*\*(\d+) failed:\*\*", report_text)
    if m_done:
        overnight_done = int(m_done.group(1))
    if m_fail:
        overnight_failed = int(m_fail.group(1))
    if overnight_done or overnight_failed:
        summary_parts.append(f"🌙 <b>Overnight:</b> {overnight_done} done, {overnight_failed} failed")

    # System health
    api_match = re.search(r"API Status.*?:\*\* (UP|DOWN)", report_text)
    stale_match = re.search(r"Stale Tasks.*?:\*\* (\d+)", report_text)
    if api_match:
        status_emoji = "✅" if api_match.group(1) == "UP" else "🔴"
        summary_parts.append(f"\n🏥 <b>System:</b> API {status_emoji}")
    if stale_match and int(stale_match.group(1)) > 0:
        summary_parts.append(f"⚠️ {stale_match.group(1)} stale tasks (>5 days)")

    # NYT headlines (just titles)
    nyt_titles = re.findall(r"\*\*(.+?)\*\*\n\[Link\]", report_text)
    if nyt_titles:
        summary_parts.append("\n📰 <b>Tech News:</b>")
        for title in nyt_titles[:3]:
            summary_parts.append(f"• {title}")

    summary_parts.append(f"\n<i>Full report: ~/AI/state/daily_report.md</i>")
    return "\n".join(summary_parts)


def send_telegram_notification(report_text):
    """Send a summary of the daily report to the Founder via Telegram Bot API."""
    token = get_telegram_bot_token()
    if not token:
        print("WARNING: No Telegram bot token found, skipping notification")
        return False

    summary = build_telegram_summary(report_text)
    url = f"https://api.telegram.org/bot{token}/sendMessage"

    try:
        resp = requests.post(url, json={
            "chat_id": TELEGRAM_FOUNDER_CHAT_ID,
            "text": summary,
            "parse_mode": "HTML",
        }, timeout=10)
        if resp.status_code == 200:
            print("Telegram notification sent to Founder")
            return True
        else:
            print(f"Telegram send failed: {resp.status_code} {resp.text}")
            return False
    except requests.RequestException as e:
        print(f"Telegram send error: {e}")
        return False


if __name__ == "__main__":
    path = generate_report()
    print(f"Report written to {path}")
    # Send summary to Founder via Telegram
    report_content = REPORT_PATH.read_text()
    send_telegram_notification(report_content)
