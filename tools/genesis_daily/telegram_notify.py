"""Telegram notification — summary builder + send via Bot API."""

import json
import logging
import os
import re
from pathlib import Path

from .utils import get_et_now, ROOT

log = logging.getLogger("genesis.daily")

TELEGRAM_FOUNDER_CHAT_ID = "7648927766"
DAILY_URL = "https://genesis-kwl.github.io/Genesis-daily/"


def get_telegram_bot_token():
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
    return os.environ.get("TELEGRAM_BOT_TOKEN", "")


def build_telegram_summary(html_content):
    """Build a concise Telegram summary from the generated HTML."""
    now = get_et_now()
    kr_weekdays = {0: "월요일", 1: "화요일", 2: "수요일", 3: "목요일", 4: "금요일", 5: "토요일", 6: "일요일"}
    hour = now.hour
    minute = now.minute
    ampm = "오전" if hour < 12 else "오후"
    display_hour = hour % 12 or 12
    time_kr = f"{ampm} {display_hour}:{minute:02d} 동부시간"
    date_line = f"{kr_weekdays[now.weekday()]}, {now.year}년 {now.month}월 {now.day}일 — {time_kr}"
    parts = [f"<b>Genesis 데일리</b>\n<i>{date_line}</i>"]

    # News headlines from Section I
    news_section = html_content.split("Genesis 업데이트")
    if len(news_section) > 1:
        headlines = re.findall(r'class="article-headline"[^>]*>(?:<a[^>]*>)?([^<]+)', news_section[0])
        if headlines:
            parts.append("\n<b>I. 뉴스</b>")
            for h in headlines[:4]:
                parts.append(f"• {h.strip()}")

    # Genesis update from Section II
    update_section = html_content.split("시스템 상태")
    if len(update_section) > 1:
        done_count = update_section[0].count("dot-good")
        if done_count:
            parts.append(f"\n<b>II. Genesis 업데이트</b>\n야간 완료 작업 {done_count}건")

    # System status from Section III
    mem_match = re.search(r'class="status-number">(\d+)', html_content)
    h_working = html_content.count("dot-good")
    h_notice = html_content.count("dot-notice")
    status_bits = []
    if mem_match:
        status_bits.append(f"메모리 {mem_match.group(1)}개")
    if h_working:
        status_bits.append(f"정상 시스템 {h_working}개")
    if h_notice:
        status_bits.append(f"주의 {h_notice}개")
    if status_bits:
        parts.append(f"\n<b>III. 시스템 상태</b>\n{' · '.join(status_bits)}")

    # Opinion headlines from Section IV
    opinion_section = html_content.split("Genesis 의견")
    if len(opinion_section) > 1:
        op_headlines = re.findall(r'class="opinion-headline">([^<]+)', opinion_section[1])
        if op_headlines:
            parts.append("\n<b>IV. Genesis 분석</b>")
            for oh in op_headlines[:2]:
                parts.append(f"→ {oh.strip()}")

    parts.append(f"\n📖 <a href='{DAILY_URL}'>전체 브리핑 보기</a>")
    return "\n".join(parts)


def send_telegram_notification(html_content):
    """Send daily briefing summary to Founder via Telegram Bot API."""
    token = get_telegram_bot_token()
    if not token:
        log.warning("No Telegram bot token found, skipping notification")
        return False

    summary = build_telegram_summary(html_content)

    try:
        from urllib.request import Request, urlopen
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        payload = json.dumps({
            "chat_id": TELEGRAM_FOUNDER_CHAT_ID,
            "text": summary,
            "parse_mode": "HTML",
        }).encode("utf-8")
        req = Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        with urlopen(req, timeout=10) as resp:
            result = json.loads(resp.read())
            if result.get("ok"):
                log.info("Telegram notification sent to Founder")
                return True
            else:
                log.warning(f"Telegram send failed: {result}")
                return False
    except Exception as e:
        log.warning(f"Telegram send error: {e}")
        return False
