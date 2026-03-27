"""Shared helpers: paths, logging, date formatting, Korean text, markdown stripping."""

import json
import logging
import os
import re
import sqlite3
from datetime import datetime, timezone, timedelta
from pathlib import Path

# ── Paths ──────────────────────────────────────────────────────────────
ROOT = Path.home() / "AI"
DAILY_REPO = Path.home() / "CoreAOS" / "genesis-daily"
MEMORY_DB = ROOT / "memory" / "genesis_memory.db"
MORNING_BRIEFING = ROOT / "state" / "morning_briefing.md"
PREDICTIONS_PATH = ROOT / "state" / "predictions.json"
OPEN_QUESTIONS = ROOT / "state" / "open_questions.json"
CHECKPOINT_PATH = ROOT / "state" / "checkpoint.md"
REMINDERS_PATH = ROOT / "state" / "daily_reminders.json"

# ── Logging ────────────────────────────────────────────────────────────
LOG_PATH = ROOT / "logs" / "genesis_daily.log"
logging.basicConfig(
    format="%(asctime)s [daily] %(levelname)s — %(message)s",
    level=logging.INFO,
    handlers=[
        logging.FileHandler(str(LOG_PATH)),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger("genesis.daily")

# ── Eastern Time ───────────────────────────────────────────────────────
ET = timezone(timedelta(hours=-4))  # EDT


def get_et_now():
    return datetime.now(ET)


def kr_date_parts():
    """Return (date_str, weekday, time_str) in Korean."""
    now = get_et_now()
    kr_weekdays = {0: "월요일", 1: "화요일", 2: "수요일", 3: "목요일", 4: "금요일", 5: "토요일", 6: "일요일"}
    date_str = f"{now.year}년 {now.month}월 {now.day}일"
    weekday = kr_weekdays[now.weekday()]
    hour = now.hour
    minute = now.minute
    ampm = "오전" if hour < 12 else "오후"
    display_hour = hour % 12 or 12
    time_str = f"{ampm} {display_hour}:{minute:02d} 동부시간"
    return date_str, weekday, time_str


# ── Brand extraction ───────────────────────────────────────────────────
BRAND_LIST = ["OpenAI", "Anthropic", "Google", "Meta", "Microsoft", "Apple", "Amazon", "NVIDIA", "Tesla", "Samsung"]


def extract_brands(text, limit=2):
    """Return list of brand proper nouns found in text."""
    lower = text.lower()
    found = [b for b in BRAND_LIST if b.lower() in lower]
    return found[:limit]


# ── Markdown stripping ─────────────────────────────────────────────────
def strip_markdown(text: str) -> str:
    """Remove all markdown formatting from text, converting to plain text suitable for HTML."""
    if not text:
        return text
    text = re.sub(r'\*\*\*(.+?)\*\*\*', r'\1', text)
    text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)
    text = re.sub(r'\*(.+?)\*', r'\1', text)
    text = re.sub(r'```[^`]*```', '', text, flags=re.DOTALL)
    text = re.sub(r'`([^`]+)`', r'\1', text)
    text = re.sub(r'^#{1,6}\s+', '', text, flags=re.MULTILINE)
    text = re.sub(r'^-{3,}$', '', text, flags=re.MULTILINE)
    text = re.sub(r'^\*{3,}$', '', text, flags=re.MULTILINE)
    text = re.sub(r'^_{3,}$', '', text, flags=re.MULTILINE)
    text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)
    text = re.sub(r'^\s*[-*+]\s+', '', text, flags=re.MULTILINE)
    text = re.sub(r'^\s*>\s+', '', text, flags=re.MULTILINE)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


# ── Data gathering (shared across orchestrator) ──────────────────────

def get_overnight_results():
    """Get overnight work results."""
    results = {}

    if MORNING_BRIEFING.exists():
        results["briefing"] = MORNING_BRIEFING.read_text().strip()

    if MEMORY_DB.exists():
        conn = sqlite3.connect(str(MEMORY_DB), timeout=5)
        total = conn.execute("SELECT COUNT(*) FROM memories WHERE status='active'").fetchone()[0]
        core = conn.execute("SELECT COUNT(*) FROM memories WHERE tier='core'").fetchone()[0]
        conn.close()
        results["memory"] = {"total": total, "core": core}

    try:
        from urllib.request import Request, urlopen
        req = Request("http://127.0.0.1:8200/api/stream?n=50", method="GET")
        with urlopen(req, timeout=5) as resp:
            events = json.loads(resp.read())
            insights = [e.get("summary", "") for e in events
                        if e.get("source") == "thinker"
                        and e.get("summary", "").upper() != "NONE"
                        and len(e.get("summary", "")) > 10]
            results["insights"] = insights[:5]
    except Exception:
        results["insights"] = []

    if PREDICTIONS_PATH.exists():
        try:
            pred = json.loads(PREDICTIONS_PATH.read_text())
            results["predictions"] = pred.get("predictions", [])[:3]
        except Exception:
            results["predictions"] = []

    if CHECKPOINT_PATH.exists():
        results["checkpoint"] = CHECKPOINT_PATH.read_text().strip()

    return results


def get_hypothesis_status():
    """Check status of the 4 hypotheses — v002 updated paths."""
    statuses = []

    # H1: Relationship snapshots (actual path: ~/genesis/memory/snapshots/)
    snap_dir = Path.home() / "genesis" / "memory" / "snapshots"
    if snap_dir.exists():
        snaps = sorted(snap_dir.glob("session_*.md"), reverse=True)
        if snaps:
            latest = snaps[0].name
            count = len(snaps)
            statuses.append(("H1: 관계 기억", "동작함", f"스냅샷 {count}개, 최신: {latest}"))
        else:
            statuses.append(("H1: 관계 기억", "대기", "스냅샷 미생성"))
    else:
        statuses.append(("H1: 관계 기억", "에러", "snapshots 디렉토리 없음"))

    # H2: Behavioral rules (check chat/CLAUDE.md for Behavior Adaptation section)
    chat_claude = ROOT / "chat" / "CLAUDE.md"
    if chat_claude.exists():
        content = chat_claude.read_text()
        has_h2 = "Behavior Adaptation" in content
        has_emotion = "Emotion Module" in content
        if has_h2:
            detail = "시간대/언어별 행동 규칙 적용 중"
            if has_emotion:
                detail += " + 감정 모듈 활성"
            statuses.append(("H2: 행동 적응", "동작함", detail))
        else:
            statuses.append(("H2: 행동 적응", "대기", "규칙 미설정"))
    else:
        statuses.append(("H2: 행동 적응", "에러", "chat/CLAUDE.md 없음"))

    # H3: Next Session Should (check latest snapshot for execution tracking)
    if snap_dir.exists():
        snaps = sorted(snap_dir.glob("session_*.md"), reverse=True)
        if snaps:
            latest_content = snaps[0].read_text()
            has_next = "Next Session Should" in latest_content
            if has_next:
                # Count items
                lines = latest_content.split("Next Session Should")[1].split("\n## ")[0].strip().split("\n")
                items = [l for l in lines if l.strip().startswith(("1.", "2.", "3.", "4.", "5.", "-"))]
                statuses.append(("H3: 세션 연속성", "동작함", f"다음 세션 할 일 {len(items)}개"))
            else:
                statuses.append(("H3: 세션 연속성", "대기", "Next Session Should 미작성"))
        else:
            statuses.append(("H3: 세션 연속성", "대기", "스냅샷 없음"))
    else:
        statuses.append(("H3: 세션 연속성", "에러", "snapshots 디렉토리 없음"))

    # H4: Predictions
    if PREDICTIONS_PATH.exists():
        try:
            pred = json.loads(PREDICTIONS_PATH.read_text())
            count = len(pred.get("predictions", []))
            generated = pred.get("generated_at", "")
            if count > 0:
                statuses.append(("H4: 선제 예측", "동작함", f"{count}개 예측 활성"))
            else:
                statuses.append(("H4: 선제 예측", "비어있음", "예측 생성 실패 — retry 대기"))
        except Exception:
            statuses.append(("H4: 선제 예측", "에러", "파싱 실패"))
    else:
        statuses.append(("H4: 선제 예측", "대기", "에이전트 사이클 후 생성"))

    return statuses


def load_reminders():
    """Load daily reminders and overnight dispatch results for today."""
    if not REMINDERS_PATH.exists():
        return [], []
    try:
        data = json.loads(REMINDERS_PATH.read_text())
        today = get_et_now().strftime("%Y-%m-%d")
        reminders = [r for r in data.get("reminders", []) if r.get("date", "") <= today]
        overnight_dispatches = data.get("overnight_dispatch_results", [])
        return reminders, overnight_dispatches
    except (json.JSONDecodeError, OSError):
        return [], []
