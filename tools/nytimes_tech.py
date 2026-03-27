#!/usr/bin/env python3
"""
NYTimes Technology Section Scraper for Genesis Daily Briefing.

Uses Playwright to fetch NYTimes Technology section headlines and
available article content. Filters for Genesis-relevant topics and
extracts strategic insights.

No login required — reads publicly available content (first paragraphs
of paywalled articles).

Usage:
    from tools.nytimes_tech import fetch_nyt_insights
    articles = fetch_nyt_insights()  # Returns list of dicts
"""

import json
import logging
import re
import subprocess
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

log = logging.getLogger("genesis.nytimes")

# Topics relevant to Genesis AOS and Founder's priorities
RELEVANT_KEYWORDS = [
    # AI industry
    "artificial intelligence", "ai ", " ai,", " ai.", "a.i.",
    "machine learning", "deep learning", "large language model", "llm",
    "generative ai", "chatbot", "chatgpt", "claude", "anthropic",
    "openai", "google ai", "meta ai", "microsoft ai",
    # Agentic systems
    "agentic", "ai agent", "autonomous", "copilot", "assistant",
    "automation", "workflow",
    # Startup / small business
    "startup", "founder", "entrepreneur", "small business",
    "solo founder", "bootstrap", "venture", "seed round", "series a",
    # Personal AI
    "personal ai", "companion", "wearable", "privacy", "local ai",
    "on-device", "edge ai",
    # Tech strategy
    "apple", "regulation", "open source", "developer tool",
    "api", "platform", "saas", "subscription",
]

NYT_TECH_URL = "https://www.nytimes.com/section/technology"
MAX_ARTICLES = 5
CACHE_PATH = Path.home() / "AI" / "state" / "nyt_cache.json"


def _is_relevant(title: str, summary: str) -> bool:
    """Check if article matches Genesis-relevant topics."""
    text = f"{title} {summary}".lower()
    return any(kw in text for kw in RELEVANT_KEYWORDS)


def _generate_insight(title: str, summary: str) -> str:
    """Generate a Genesis-relevant insight from article content.

    This is a heuristic mapper — maps article themes to Genesis implications.
    Not AI-generated, just pattern matching to relevant strategic angles.
    """
    text = f"{title} {summary}".lower()

    if any(k in text for k in ["agentic", "ai agent", "autonomous", "copilot"]):
        return "Agentic AI space is moving — validates Genesis AOS direction. Watch for positioning shifts."
    if any(k in text for k in ["personal ai", "companion", "on-device", "local ai", "edge ai"]):
        return "Personal/local AI gaining attention — aligns with Genesis sovereign compute principle."
    if any(k in text for k in ["startup", "founder", "entrepreneur", "solo founder", "bootstrap"]):
        return "Startup ecosystem signal — relevant to Genesis target user (solo founders, immigrant entrepreneurs)."
    if any(k in text for k in ["regulation", "policy", "congress", "eu ai act", "safety"]):
        return "Regulatory landscape shifting — may affect AI product distribution or compliance requirements."
    if any(k in text for k in ["openai", "anthropic", "google ai", "meta ai", "microsoft ai"]):
        return "Major AI player move — monitor for platform risk, partnership opportunities, or competitive shifts."
    if any(k in text for k in ["privacy", "data", "surveillance", "encryption"]):
        return "Privacy/data narrative — reinforces Genesis local-first, sovereign compute positioning."
    if any(k in text for k in ["small business", "workflow", "automation", "saas", "subscription"]):
        return "SMB tech adoption signal — relevant to Genesis small biz AI workflow initiative (70% allocation)."
    if any(k in text for k in ["apple", "developer", "platform", "api"]):
        return "Platform ecosystem update — may impact VX distribution or Genesis toolchain."
    if any(k in text for k in ["open source", "llm", "large language model"]):
        return "Open model ecosystem evolving — watch for opportunities to reduce Genesis dependency on any single provider."

    return "Industry signal — monitor for strategic relevance to Genesis roadmap."


def _scrape_with_playwright() -> list[dict]:
    """Use Python Playwright to scrape NYTimes Technology section.

    Returns list of dicts with keys: title, url, summary.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        log.warning("playwright not installed — pip install playwright")
        return []

    articles = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                           "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
            page = context.new_page()
            page.goto(NYT_TECH_URL, wait_until="domcontentloaded", timeout=30000)

            # Wait for articles to render
            try:
                page.wait_for_selector("article", timeout=10000)
            except Exception:
                pass

            # Extract article data from the section page
            raw = page.evaluate("""() => {
                const results = [];
                const storyEls = document.querySelectorAll(
                    'article, [data-testid="story"], .story-wrapper, ol li'
                );
                for (const el of storyEls) {
                    if (results.length >= 15) break;
                    const linkEl = el.querySelector('a[href*="/20"]');
                    const titleEl = el.querySelector('h2, h3, [data-testid="titleText"]');
                    const summaryEl = el.querySelector('p, [data-testid="summaryText"]');
                    if (!titleEl) continue;
                    const title = titleEl.textContent.trim();
                    const url = linkEl ? linkEl.href : '';
                    const summary = summaryEl ? summaryEl.textContent.trim() : '';
                    if (title && title.length > 10) {
                        results.push({ title, url, summary });
                    }
                }
                return results;
            }""")

            articles = raw if isinstance(raw, list) else []

            # Fetch first few paragraphs of top articles for deeper content
            for i in range(min(len(articles), 5)):
                url = articles[i].get("url")
                if not url:
                    continue
                try:
                    art_page = context.new_page()
                    art_page.goto(url, wait_until="domcontentloaded", timeout=15000)
                    extra = art_page.evaluate("""() => {
                        const ps = document.querySelectorAll(
                            'article p, [data-testid="article-body"] p, .StoryBodyCompanionColumn p'
                        );
                        const texts = [];
                        for (let j = 0; j < Math.min(ps.length, 3); j++) {
                            const t = ps[j].textContent.trim();
                            if (t.length > 30) texts.push(t);
                        }
                        return texts.join(' ');
                    }""")
                    if extra:
                        articles[i]["summary"] = (
                            (articles[i].get("summary", "") + " " + extra).strip()
                        )
                    art_page.close()
                except Exception:
                    pass

            browser.close()

    except Exception as e:
        log.warning(f"Playwright scrape failed: {e}")
        return []

    return articles


def _scrape_with_curl_fallback() -> list[dict]:
    """Fallback: use curl + basic HTML parsing if Playwright unavailable."""
    try:
        result = subprocess.run(
            ["curl", "-s", "-L", "--max-time", "15",
             "-H", "User-Agent: Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)",
             NYT_TECH_URL],
            capture_output=True, text=True, timeout=20,
        )
        if result.returncode != 0:
            return []

        html = result.stdout
        articles = []

        # Basic regex extraction of headlines from NYTimes HTML
        # Look for story headlines in h2/h3 tags with links
        pattern = r'<h[23][^>]*>.*?<a[^>]*href="(https://www\.nytimes\.com/\d{4}/[^"]+)"[^>]*>([^<]+)</a>'
        matches = re.findall(pattern, html, re.DOTALL)

        for url, title in matches[:15]:
            title = title.strip()
            if len(title) > 10:
                articles.append({"title": title, "url": url, "summary": ""})

        return articles

    except (subprocess.SubprocessError, subprocess.TimeoutExpired):
        return []


def fetch_nyt_insights() -> list[dict]:
    """Main entry point. Returns list of Genesis-relevant article insights.

    Each item: {title, url, summary, insight, timestamp}
    Returns up to MAX_ARTICLES items, filtered for relevance.
    """
    now = datetime.now(timezone.utc)
    today_str = now.strftime("%Y-%m-%d")

    # Check cache — don't scrape more than once per day
    if CACHE_PATH.exists():
        try:
            cache = json.loads(CACHE_PATH.read_text())
            if cache.get("date") == today_str and cache.get("articles"):
                log.info(f"Using cached NYTimes data from {today_str}")
                return cache["articles"]
        except (json.JSONDecodeError, OSError):
            pass

    log.info("Fetching NYTimes Technology section...")

    # Try Playwright first, fall back to curl
    raw_articles = _scrape_with_playwright()
    if not raw_articles:
        log.info("Playwright unavailable or failed, trying curl fallback...")
        raw_articles = _scrape_with_curl_fallback()

    if not raw_articles:
        log.warning("No articles fetched from NYTimes")
        return []

    # Deduplicate by URL or title
    seen_urls = set()
    seen_titles = set()
    deduped = []
    for article in raw_articles:
        url = article.get("url", "")
        title = article.get("title", "").strip()
        title_key = title.lower()
        if url and url in seen_urls:
            continue
        if title_key in seen_titles:
            continue
        if url:
            seen_urls.add(url)
        seen_titles.add(title_key)
        deduped.append(article)

    # Filter for relevance
    relevant = []
    for article in deduped:
        title = article.get("title", "")
        summary = article.get("summary", "")
        if _is_relevant(title, summary):
            insight = _generate_insight(title, summary)
            relevant.append({
                "title": title,
                "url": article.get("url", ""),
                "summary": summary[:600] if summary else "",
                "insight": insight,
                "timestamp": now.isoformat(),
            })
            if len(relevant) >= MAX_ARTICLES:
                break

    # If no relevant articles found, take top 3 as general awareness
    if not relevant and deduped:
        for article in deduped[:3]:
            relevant.append({
                "title": article.get("title", ""),
                "url": article.get("url", ""),
                "summary": (article.get("summary", "") or "")[:300],
                "insight": "General tech industry signal — monitor for emerging relevance.",
                "timestamp": now.isoformat(),
            })

    # Cache results
    try:
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        CACHE_PATH.write_text(json.dumps({
            "date": today_str,
            "fetched": now.isoformat(),
            "articles": relevant,
        }, indent=2))
    except OSError as e:
        log.warning(f"Failed to cache NYTimes data: {e}")

    log.info(f"NYTimes: {len(relevant)} relevant articles from {len(raw_articles)} total")
    return relevant


def format_markdown(articles: list[dict]) -> str:
    """Format articles as markdown section for daily_report.md."""
    if not articles:
        return "## NYTimes Tech Intelligence\n\nNo relevant articles today.\n"

    lines = ["## NYTimes Tech Intelligence", ""]
    for a in articles:
        title = a.get("title", "Untitled")
        insight = a.get("insight", "")
        url = a.get("url", "")
        lines.append(f"**{title}**")
        if url:
            lines.append(f"[Link]({url})")
        lines.append(f"*Genesis angle:* {insight}")
        lines.append("")

    return "\n".join(lines)


def format_html(articles: list[dict]) -> str:
    """Format articles as HTML section for genesis_daily_unified.py."""
    if not articles:
        return '<p class="summary">No relevant NYTimes tech articles today.</p>'

    html_parts = []
    for a in articles:
        title = a.get("title", "Untitled")
        insight = a.get("insight", "")
        url = a.get("url", "")

        title_html = f'<a href="{url}" style="color:#1a1a1a;text-decoration:none;border-bottom:1px solid #ccc">{title}</a>' if url else title

        html_parts.append(f"""<div class="story">
<h3>{title_html}</h3>
<p class="summary" style="font-style:italic;color:#555">{insight}</p>
</div>""")

    return "\n".join(html_parts)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    articles = fetch_nyt_insights()
    if articles:
        print(format_markdown(articles))
    else:
        print("No articles fetched. Check logs for details.")
