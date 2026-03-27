#!/usr/bin/env python3
"""
Genesis Daily — Modular Orchestrator
Calls each section module, assembles HTML, publishes to GitHub Pages, sends Telegram.

Schedule: 8:30 AM ET daily
Run manually: python3 -m tools.genesis_daily.main  (from ~/AI)
"""

import os
import subprocess
import sys
from pathlib import Path

# Ensure import paths
ROOT = Path.home() / "AI"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "core"))

from tools.genesis_daily.utils import (
    DAILY_REPO, get_et_now, kr_date_parts, log,
    get_overnight_results, get_hypothesis_status, load_reminders,
)
from tools.genesis_daily.news import get_news_from_memory, build_news_html
from tools.genesis_daily.update import build_update_html
from tools.genesis_daily.system_status import build_system_status_html
from tools.genesis_daily.opinions import build_opinions_html
from tools.genesis_daily.template import build_page
from tools.genesis_daily.telegram_notify import send_telegram_notification
from tools.nytimes_tech import fetch_nyt_insights


def generate_html():
    """Gather data, build each section, assemble final HTML."""
    date_str, weekday, time_str = kr_date_parts()

    # Data gathering
    research_news = get_news_from_memory()
    overnight = get_overnight_results()
    hypotheses = get_hypothesis_status()
    nyt_articles = fetch_nyt_insights()
    reminders, overnight_dispatches = load_reminders()
    insights = overnight.get("insights", [])

    # Build sections
    news_html = build_news_html(nyt_articles, research_news)
    update_html = build_update_html(overnight, hypotheses, reminders, overnight_dispatches, insights)
    system_html = build_system_status_html(overnight, hypotheses)
    opinions_html = build_opinions_html(nyt_articles, research_news, overnight)

    # Assemble
    return build_page(date_str, weekday, time_str, news_html, update_html, system_html, opinions_html)


def publish(html):
    """Write HTML to index.html and push to GitHub Pages."""
    if not DAILY_REPO.exists():
        log.error(f"Genesis Daily repo not found: {DAILY_REPO}")
        return False

    index_path = DAILY_REPO / "index.html"
    index_path.write_text(html)
    log.info(f"HTML written: {index_path}")

    try:
        os.chdir(str(DAILY_REPO))
        now = get_et_now()
        subprocess.run(["git", "add", "index.html"], check=True, capture_output=True)
        subprocess.run(
            ["git", "commit", "-m", f"데일리 브리핑 {now.strftime('%Y-%m-%d %H:%M')}"],
            check=True, capture_output=True,
        )
        subprocess.run(["git", "push"], check=True, capture_output=True)
        log.info("Pushed to GitHub Pages")
        return True
    except subprocess.CalledProcessError as e:
        log.warning(f"Git push failed: {e.stderr.decode()[:200] if e.stderr else str(e)}")
        return False


def main():
    log.info("Genesis Daily (modular) — generating")
    html_content = generate_html()
    success = publish(html_content)
    if success:
        log.info("Done — published to GitHub Pages")
    else:
        log.warning("Generation complete but push may have failed")

    tg_ok = send_telegram_notification(html_content)
    if tg_ok:
        log.info("Telegram summary delivered")


if __name__ == "__main__":
    main()
