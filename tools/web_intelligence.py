#!/usr/bin/env python3
"""
Genesis Web Intelligence — Autonomous multi-source web reader.

Reads tech news from multiple sources, filters for Genesis-relevant topics,
and appends timestamped insights to ~/AI/state/web_intelligence.md.

Sources (21 feeds across 13 categories):
  - Anthropic blog + research
  - Claude updates (changelog, support)
  - Claude Code updates
  - OpenAI blog
  - ChatGPT updates
  - Google AI (Google AI Blog, DeepMind)
  - Meta AI
  - The Verge AI
  - MIT Technology Review AI
  - Ars Technica AI
  - AI Newsletters: The Batch (Andrew Ng), Import AI, Ben's Bites
  - Open Source AI: Hugging Face blog, LangChain blog
  - Agent Frameworks: CrewAI, AutoGen, LangGraph
  - Hacker News, TechCrunch, Product Hunt, NYTimes Tech (original)

Filtered for: Genesis development, agentic AI, personal AI, AI infrastructure,
enterprise AI adoption.

Called by the agent loop every 10 minutes.

Usage:
    python3 ~/AI/tools/web_intelligence.py          # Run once, append to state file
    from tools.web_intelligence import run_web_intelligence_cycle
    run_web_intelligence_cycle()                     # Programmatic
"""

import json
import logging
import re
import subprocess
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError

log = logging.getLogger("genesis.web_intel")

ROOT = Path.home() / "AI"
STATE_FILE = ROOT / "state" / "web_intelligence.md"
CACHE_DIR = ROOT / "state" / "web_intel_cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

# Relevance keywords — aligned with Genesis priorities
RELEVANT_KEYWORDS = [
    # AI / LLM
    "artificial intelligence", "ai ", " ai,", " ai.", "a.i.",
    "machine learning", "large language model", "llm",
    "generative ai", "chatbot", "chatgpt", "claude", "anthropic",
    "openai", "google ai", "meta ai", "microsoft ai", "gemini",
    "deepmind", "llama", "mistral", "hugging face",
    # Agentic systems
    "agentic", "ai agent", "autonomous", "copilot", "ai assistant",
    "automation", "workflow", "mcp", "tool use", "function calling",
    "crewai", "autogen", "langgraph", "langchain", "agent framework",
    "multi-agent", "orchestration",
    # AI infrastructure
    "ai infrastructure", "inference", "fine-tuning", "rag",
    "retrieval augmented", "vector database", "embedding",
    "context window", "token", "prompt engineering",
    # Startup / small business
    "startup", "founder", "entrepreneur", "small business",
    "solo founder", "bootstrap", "yc", "y combinator",
    # Personal AI / local
    "personal ai", "companion", "wearable", "privacy", "local ai",
    "on-device", "edge ai", "sovereign",
    # Enterprise AI adoption
    "enterprise ai", "ai adoption", "digital transformation",
    "ai strategy", "ai deployment",
    # UX / Design
    "ux", "user experience", "design system", "interface", "swiftui",
    "accessibility",
    # Strategy
    "platform", "saas", "subscription", "open source",
    "developer tool", "api", "marketplace",
]

MAX_PER_SOURCE = 5


def _is_relevant(title: str, summary: str = "") -> bool:
    text = f"{title} {summary}".lower()
    return any(kw in text for kw in RELEVANT_KEYWORDS)


def _is_relevant_ai_source(title: str, summary: str = "") -> bool:
    """For dedicated AI sources, everything is relevant — just check it's not empty."""
    return bool(title.strip())


def _tag_topic(title: str, summary: str = "") -> str:
    text = f"{title} {summary}".lower()
    if any(k in text for k in ["agentic", "ai agent", "autonomous", "copilot", "tool use",
                                "function calling", "crewai", "autogen", "langgraph",
                                "multi-agent", "agent framework"]):
        return "Agentic AI"
    if any(k in text for k in ["personal ai", "companion", "on-device", "local ai", "edge ai", "sovereign"]):
        return "Personal/Local AI"
    if any(k in text for k in ["claude", "anthropic", "claude code"]):
        return "Anthropic/Claude"
    if any(k in text for k in ["openai", "chatgpt", "gpt-"]):
        return "OpenAI/ChatGPT"
    if any(k in text for k in ["google ai", "deepmind", "gemini"]):
        return "Google AI"
    if any(k in text for k in ["meta ai", "llama"]):
        return "Meta AI"
    if any(k in text for k in ["hugging face", "langchain", "open source", "llm", "large language model"]):
        return "Open Source AI"
    if any(k in text for k in ["ai infrastructure", "inference", "fine-tuning", "rag", "vector",
                                "embedding", "context window"]):
        return "AI Infrastructure"
    if any(k in text for k in ["enterprise ai", "ai adoption", "ai strategy", "ai deployment"]):
        return "Enterprise AI"
    if any(k in text for k in ["startup", "founder", "entrepreneur", "solo founder", "bootstrap", "yc"]):
        return "Startup Ecosystem"
    if any(k in text for k in ["small business", "smb", "workflow", "automation", "saas"]):
        return "SMB Tech"
    if any(k in text for k in ["ux", "design", "interface", "swiftui", "accessibility"]):
        return "UX/Design"
    if any(k in text for k in ["regulation", "policy", "congress", "eu ai", "safety"]):
        return "AI Regulation"
    if any(k in text for k in ["privacy", "data", "encryption", "security"]):
        return "Privacy/Security"
    return "General Tech"


def _get_json(url: str, timeout: int = 15) -> dict | list | None:
    try:
        req = Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                          "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        })
        with urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())
    except Exception as e:
        log.warning(f"GET {url} failed: {e}")
        return None


def _get_html(url: str, timeout: int = 15) -> str:
    try:
        result = subprocess.run(
            ["curl", "-s", "-L", "--max-time", str(timeout),
             "-H", "User-Agent: Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)",
             url],
            capture_output=True, text=True, timeout=timeout + 5,
        )
        return result.stdout if result.returncode == 0 else ""
    except Exception as e:
        log.warning(f"curl {url} failed: {e}")
        return ""


def _parse_rss(xml: str, source_name: str, relevance_fn=None, max_items: int = 0) -> list[dict]:
    """Generic RSS/Atom feed parser. Returns list of article dicts."""
    if relevance_fn is None:
        relevance_fn = _is_relevant
    if max_items <= 0:
        max_items = MAX_PER_SOURCE

    articles = []
    items = re.findall(r'<item>(.*?)</item>', xml, re.DOTALL)
    if not items:
        # Try Atom format
        items = re.findall(r'<entry>(.*?)</entry>', xml, re.DOTALL)

    for item_xml in items[:30]:
        # Title — try CDATA first, then plain
        title_m = re.search(r'<title><!\[CDATA\[(.*?)\]\]></title>', item_xml)
        if not title_m:
            title_m = re.search(r'<title[^>]*>(.*?)</title>', item_xml, re.DOTALL)

        # Link — RSS <link> or Atom <link href="...">
        link_m = re.search(r'<link>(.*?)</link>', item_xml)
        if not link_m:
            link_m = re.search(r'<link[^>]*href=["\']([^"\']+)["\']', item_xml)

        # Description
        desc_m = re.search(r'<description><!\[CDATA\[(.*?)\]\]></description>', item_xml, re.DOTALL)
        if not desc_m:
            desc_m = re.search(r'<description>(.*?)</description>', item_xml, re.DOTALL)
        if not desc_m:
            desc_m = re.search(r'<summary[^>]*>(.*?)</summary>', item_xml, re.DOTALL)
        if not desc_m:
            desc_m = re.search(r'<content[^>]*>(.*?)</content>', item_xml, re.DOTALL)

        title = title_m.group(1).strip() if title_m else ""
        # Clean HTML entities from title
        title = re.sub(r'<[^>]+>', '', title).strip()
        url = link_m.group(1).strip() if link_m else ""
        desc = desc_m.group(1).strip() if desc_m else ""
        desc = re.sub(r'<[^>]+>', '', desc)[:200]

        if title and relevance_fn(title, desc):
            articles.append({
                "source": source_name,
                "title": title,
                "url": url,
                "summary": desc,
            })
            if len(articles) >= max_items:
                break

    return articles


# ══════════════════════════════════════════════════════════════════════════════
# ORIGINAL SOURCES
# ══════════════════════════════════════════════════════════════════════════════

# ── Source: Hacker News (official API, no scraping needed) ──

def fetch_hackernews() -> list[dict]:
    """Fetch top HN stories via official API."""
    articles = []
    top_ids = _get_json("https://hacker-news.firebaseio.com/v0/topstories.json")
    if not top_ids:
        return []

    for story_id in top_ids[:30]:  # Check top 30, filter down
        item = _get_json(f"https://hacker-news.firebaseio.com/v0/item/{story_id}.json")
        if not item or item.get("type") != "story":
            continue
        title = item.get("title", "")
        url = item.get("url", f"https://news.ycombinator.com/item?id={story_id}")
        score = item.get("score", 0)
        if _is_relevant(title) and score >= 20:
            articles.append({
                "source": "Hacker News",
                "title": title,
                "url": url,
                "score": score,
                "summary": f"HN score: {score}, {item.get('descendants', 0)} comments",
            })
            if len(articles) >= MAX_PER_SOURCE:
                break

    return articles


# ── Source: TechCrunch (RSS feed) ──

def fetch_techcrunch() -> list[dict]:
    """Fetch TechCrunch via RSS feed (XML)."""
    xml = _get_html("https://techcrunch.com/feed/")
    if not xml:
        return []
    return _parse_rss(xml, "TechCrunch")


# ── Source: Product Hunt (daily top) ──

def fetch_producthunt() -> list[dict]:
    """Fetch Product Hunt front page via HTML scraping."""
    articles = []
    html = _get_html("https://www.producthunt.com/")
    if not html:
        return []

    products = re.findall(
        r'data-test="post-name"[^>]*>([^<]+)</.*?data-test="post-tagline"[^>]*>([^<]+)<',
        html, re.DOTALL
    )
    if not products:
        products = re.findall(
            r'<h3[^>]*>([^<]{5,80})</h3>.*?<(?:p|span)[^>]*>([^<]{10,200})<',
            html, re.DOTALL
        )

    for name, tagline in products[:15]:
        name = name.strip()
        tagline = tagline.strip()
        if _is_relevant(name, tagline):
            articles.append({
                "source": "Product Hunt",
                "title": name,
                "url": "https://www.producthunt.com",
                "summary": tagline,
            })
            if len(articles) >= MAX_PER_SOURCE:
                break

    return articles


# ── Source: NYTimes Tech (reuse existing tool) ──

def fetch_nytimes() -> list[dict]:
    """Fetch NYTimes using existing nytimes_tech module."""
    articles = []
    try:
        sys.path.insert(0, str(ROOT))
        from tools.nytimes_tech import fetch_nyt_insights
        nyt = fetch_nyt_insights()
        for a in nyt[:MAX_PER_SOURCE]:
            articles.append({
                "source": "NYTimes",
                "title": a.get("title", ""),
                "url": a.get("url", ""),
                "summary": a.get("summary", "")[:200],
                "insight": a.get("insight", ""),
            })
    except Exception as e:
        log.warning(f"NYTimes fetch failed: {e}")
    return articles


# ══════════════════════════════════════════════════════════════════════════════
# NEW SOURCES — AI Labs & Products
# ══════════════════════════════════════════════════════════════════════════════

# ── 1. Anthropic Blog + Research ──

def fetch_anthropic() -> list[dict]:
    """Fetch Anthropic news and research via RSS/HTML."""
    articles = []
    # Anthropic news RSS
    xml = _get_html("https://www.anthropic.com/rss.xml")
    if xml:
        articles.extend(_parse_rss(xml, "Anthropic Blog", _is_relevant_ai_source, MAX_PER_SOURCE))

    # Also try the research feed if separate
    if len(articles) < MAX_PER_SOURCE:
        xml2 = _get_html("https://www.anthropic.com/research/rss.xml")
        if xml2:
            remaining = MAX_PER_SOURCE - len(articles)
            articles.extend(_parse_rss(xml2, "Anthropic Research", _is_relevant_ai_source, remaining))

    # Fallback: scrape news page
    if not articles:
        html = _get_html("https://www.anthropic.com/news")
        if html:
            links = re.findall(r'<a[^>]*href="(/news/[^"]+)"[^>]*>.*?(?:<h[23][^>]*>|class="[^"]*title[^"]*"[^>]*>)([^<]+)<', html, re.DOTALL)
            if not links:
                links = re.findall(r'href="(/news/[^"]+)"[^>]*>\s*([^<]{10,120})\s*<', html)
            for path, title in links[:MAX_PER_SOURCE]:
                title = title.strip()
                if title:
                    articles.append({
                        "source": "Anthropic Blog",
                        "title": title,
                        "url": f"https://www.anthropic.com{path}",
                        "summary": "",
                    })

    return articles[:MAX_PER_SOURCE]


# ── 2. Claude Updates ──

def fetch_claude_updates() -> list[dict]:
    """Fetch Claude changelog and support updates."""
    articles = []

    # Claude.ai changelog — try RSS first
    xml = _get_html("https://claude.ai/changelog/rss.xml")
    if xml and "<item>" in xml or "<entry>" in xml:
        articles.extend(_parse_rss(xml, "Claude Changelog", _is_relevant_ai_source, MAX_PER_SOURCE))

    # Support/docs updates
    xml2 = _get_html("https://docs.anthropic.com/en/changelog/rss.xml")
    if xml2 and ("<item>" in xml2 or "<entry>" in xml2):
        remaining = MAX_PER_SOURCE - len(articles)
        if remaining > 0:
            articles.extend(_parse_rss(xml2, "Claude API Changelog", _is_relevant_ai_source, remaining))

    # Fallback: scrape changelog page
    if not articles:
        html = _get_html("https://docs.anthropic.com/en/changelog")
        if html:
            entries = re.findall(r'<h[23][^>]*>([^<]{5,150})</h[23]>', html)
            for title in entries[:MAX_PER_SOURCE]:
                title = title.strip()
                if title:
                    articles.append({
                        "source": "Claude Updates",
                        "title": title,
                        "url": "https://docs.anthropic.com/en/changelog",
                        "summary": "",
                    })

    return articles[:MAX_PER_SOURCE]


# ── 3. Claude Code Updates ──

def fetch_claude_code() -> list[dict]:
    """Fetch Claude Code release notes from GitHub."""
    articles = []

    # GitHub releases API for claude-code (anthropics/claude-code)
    releases = _get_json("https://api.github.com/repos/anthropics/claude-code/releases?per_page=5")
    if releases and isinstance(releases, list):
        for rel in releases[:MAX_PER_SOURCE]:
            name = rel.get("name", "") or rel.get("tag_name", "")
            body = rel.get("body", "")
            body_clean = re.sub(r'[#*`\[\]]', '', body)[:200]
            if name:
                articles.append({
                    "source": "Claude Code",
                    "title": f"Claude Code {name}",
                    "url": rel.get("html_url", "https://github.com/anthropics/claude-code/releases"),
                    "summary": body_clean,
                })

    return articles[:MAX_PER_SOURCE]


# ── 4. OpenAI Blog ──

def fetch_openai() -> list[dict]:
    """Fetch OpenAI blog via RSS."""
    xml = _get_html("https://openai.com/blog/rss.xml")
    if xml and ("<item>" in xml or "<entry>" in xml):
        return _parse_rss(xml, "OpenAI Blog", _is_relevant_ai_source, MAX_PER_SOURCE)

    # Fallback: try Atom feed
    xml2 = _get_html("https://openai.com/blog/rss/")
    if xml2 and ("<item>" in xml2 or "<entry>" in xml2):
        return _parse_rss(xml2, "OpenAI Blog", _is_relevant_ai_source, MAX_PER_SOURCE)

    # Fallback: scrape blog page
    articles = []
    html = _get_html("https://openai.com/blog")
    if html:
        links = re.findall(r'href="(/blog/[^"]+)"[^>]*>\s*([^<]{10,120})\s*<', html)
        seen_paths = set()
        for path, title in links:
            title = title.strip()
            if title and path not in seen_paths:
                seen_paths.add(path)
                articles.append({
                    "source": "OpenAI Blog",
                    "title": title,
                    "url": f"https://openai.com{path}",
                    "summary": "",
                })
                if len(articles) >= MAX_PER_SOURCE:
                    break

    return articles


# ── 5. ChatGPT Updates ──

def fetch_chatgpt_updates() -> list[dict]:
    """Fetch ChatGPT release notes and updates."""
    articles = []

    # OpenAI changelog/release notes
    html = _get_html("https://help.openai.com/en/articles/6825453-chatgpt-release-notes")
    if html:
        # Extract update headings
        headings = re.findall(r'<h[23][^>]*>([^<]{5,150})</h[23]>', html)
        for title in headings[:MAX_PER_SOURCE]:
            title = title.strip()
            if title and any(kw in title.lower() for kw in ["chatgpt", "gpt", "update", "new", "feature", "model"]):
                articles.append({
                    "source": "ChatGPT Updates",
                    "title": title,
                    "url": "https://help.openai.com/en/articles/6825453-chatgpt-release-notes",
                    "summary": "",
                })

    return articles[:MAX_PER_SOURCE]


# ══════════════════════════════════════════════════════════════════════════════
# NEW SOURCES — Big Tech AI Labs
# ══════════════════════════════════════════════════════════════════════════════

# ── 6. Google AI (Blog + DeepMind) ──

def fetch_google_ai() -> list[dict]:
    """Fetch Google AI Blog and DeepMind via RSS."""
    articles = []

    # Google AI Blog RSS
    xml = _get_html("https://blog.google/technology/ai/rss/")
    if xml and ("<item>" in xml or "<entry>" in xml):
        articles.extend(_parse_rss(xml, "Google AI Blog", _is_relevant_ai_source, MAX_PER_SOURCE))

    # DeepMind blog RSS
    if len(articles) < MAX_PER_SOURCE:
        xml2 = _get_html("https://deepmind.google/blog/rss.xml")
        if xml2 and ("<item>" in xml2 or "<entry>" in xml2):
            remaining = MAX_PER_SOURCE - len(articles)
            articles.extend(_parse_rss(xml2, "DeepMind", _is_relevant_ai_source, remaining))

    # Fallback: scrape DeepMind blog
    if len(articles) < 2:
        html = _get_html("https://deepmind.google/discover/blog/")
        if html:
            links = re.findall(r'href="(/discover/blog/[^"]+)"[^>]*>.*?<[^>]*>([^<]{10,120})<', html, re.DOTALL)
            for path, title in links[:MAX_PER_SOURCE - len(articles)]:
                title = title.strip()
                if title:
                    articles.append({
                        "source": "DeepMind",
                        "title": title,
                        "url": f"https://deepmind.google{path}",
                        "summary": "",
                    })

    return articles[:MAX_PER_SOURCE]


# ── 7. Meta AI ──

def fetch_meta_ai() -> list[dict]:
    """Fetch Meta AI blog."""
    articles = []

    # Meta AI blog RSS
    xml = _get_html("https://ai.meta.com/blog/rss/")
    if xml and ("<item>" in xml or "<entry>" in xml):
        return _parse_rss(xml, "Meta AI", _is_relevant_ai_source, MAX_PER_SOURCE)

    # Fallback: scrape blog
    html = _get_html("https://ai.meta.com/blog/")
    if html:
        links = re.findall(r'href="(/blog/[^"]+)"[^>]*>.*?(?:<h[23][^>]*>|<span[^>]*>)([^<]{10,120})<', html, re.DOTALL)
        if not links:
            links = re.findall(r'href="(/blog/[^"]+)"[^>]*>\s*([^<]{10,120})\s*<', html)
        seen = set()
        for path, title in links:
            title = title.strip()
            if title and path not in seen:
                seen.add(path)
                articles.append({
                    "source": "Meta AI",
                    "title": title,
                    "url": f"https://ai.meta.com{path}",
                    "summary": "",
                })
                if len(articles) >= MAX_PER_SOURCE:
                    break

    return articles


# ══════════════════════════════════════════════════════════════════════════════
# NEW SOURCES — Tech Media AI Sections
# ══════════════════════════════════════════════════════════════════════════════

# ── 8. The Verge AI Section ──

def fetch_verge_ai() -> list[dict]:
    """Fetch The Verge AI section via RSS."""
    xml = _get_html("https://www.theverge.com/rss/ai-artificial-intelligence/index.xml")
    if xml and ("<item>" in xml or "<entry>" in xml):
        return _parse_rss(xml, "The Verge AI", _is_relevant_ai_source, MAX_PER_SOURCE)

    # Fallback: main feed filtered
    xml2 = _get_html("https://www.theverge.com/rss/index.xml")
    if xml2:
        return _parse_rss(xml2, "The Verge", _is_relevant, MAX_PER_SOURCE)

    return []


# ── 9. MIT Technology Review AI ──

def fetch_mit_tech_review() -> list[dict]:
    """Fetch MIT Technology Review AI section."""
    xml = _get_html("https://www.technologyreview.com/topic/artificial-intelligence/feed")
    if xml and ("<item>" in xml or "<entry>" in xml):
        return _parse_rss(xml, "MIT Tech Review", _is_relevant_ai_source, MAX_PER_SOURCE)

    # Fallback: main feed filtered for AI
    xml2 = _get_html("https://www.technologyreview.com/feed/")
    if xml2:
        return _parse_rss(xml2, "MIT Tech Review", _is_relevant, MAX_PER_SOURCE)

    return []


# ── 10. Ars Technica AI ──

def fetch_ars_technica() -> list[dict]:
    """Fetch Ars Technica AI coverage via RSS."""
    xml = _get_html("https://feeds.arstechnica.com/arstechnica/technology-lab")
    if xml and ("<item>" in xml or "<entry>" in xml):
        return _parse_rss(xml, "Ars Technica", _is_relevant, MAX_PER_SOURCE)

    # Fallback: main feed
    xml2 = _get_html("https://feeds.arstechnica.com/arstechnica/index")
    if xml2:
        return _parse_rss(xml2, "Ars Technica", _is_relevant, MAX_PER_SOURCE)

    return []


# ══════════════════════════════════════════════════════════════════════════════
# NEW SOURCES — AI Newsletters & Blogs
# ══════════════════════════════════════════════════════════════════════════════

# ── 11a. The Batch (Andrew Ng / DeepLearning.AI) ──

def fetch_the_batch() -> list[dict]:
    """Fetch The Batch newsletter by Andrew Ng."""
    xml = _get_html("https://www.deeplearning.ai/the-batch/feed/")
    if xml and ("<item>" in xml or "<entry>" in xml):
        return _parse_rss(xml, "The Batch (Andrew Ng)", _is_relevant_ai_source, MAX_PER_SOURCE)

    # Fallback: scrape
    html = _get_html("https://www.deeplearning.ai/the-batch/")
    if html:
        articles = []
        links = re.findall(r'href="(https://www\.deeplearning\.ai/the-batch/[^"]+)"[^>]*>\s*([^<]{10,120})\s*<', html)
        seen = set()
        for url, title in links:
            title = title.strip()
            if title and url not in seen:
                seen.add(url)
                articles.append({
                    "source": "The Batch (Andrew Ng)",
                    "title": title,
                    "url": url,
                    "summary": "",
                })
                if len(articles) >= MAX_PER_SOURCE:
                    break
        return articles

    return []


# ── 11b. Import AI ──

def fetch_import_ai() -> list[dict]:
    """Fetch Import AI newsletter by Jack Clark."""
    xml = _get_html("https://importai.substack.com/feed")
    if xml and ("<item>" in xml or "<entry>" in xml):
        return _parse_rss(xml, "Import AI", _is_relevant_ai_source, MAX_PER_SOURCE)
    return []


# ── 11c. Ben's Bites ──

def fetch_bens_bites() -> list[dict]:
    """Fetch Ben's Bites AI newsletter."""
    xml = _get_html("https://bensbites.beehiiv.com/feed")
    if xml and ("<item>" in xml or "<entry>" in xml):
        return _parse_rss(xml, "Ben's Bites", _is_relevant_ai_source, MAX_PER_SOURCE)

    # Try alternate feed URL
    xml2 = _get_html("https://www.bensbites.co/feed")
    if xml2 and ("<item>" in xml2 or "<entry>" in xml2):
        return _parse_rss(xml2, "Ben's Bites", _is_relevant_ai_source, MAX_PER_SOURCE)

    return []


# ══════════════════════════════════════════════════════════════════════════════
# NEW SOURCES — Open Source AI
# ══════════════════════════════════════════════════════════════════════════════

# ── 12a. Hugging Face Blog ──

def fetch_huggingface() -> list[dict]:
    """Fetch Hugging Face blog."""
    xml = _get_html("https://huggingface.co/blog/feed.xml")
    if xml and ("<item>" in xml or "<entry>" in xml):
        return _parse_rss(xml, "Hugging Face Blog", _is_relevant_ai_source, MAX_PER_SOURCE)

    # Fallback: scrape
    html = _get_html("https://huggingface.co/blog")
    if html:
        articles = []
        links = re.findall(r'href="(/blog/[^"]+)"[^>]*>\s*([^<]{10,120})\s*<', html)
        seen = set()
        for path, title in links:
            title = title.strip()
            if title and path not in seen:
                seen.add(path)
                articles.append({
                    "source": "Hugging Face Blog",
                    "title": title,
                    "url": f"https://huggingface.co{path}",
                    "summary": "",
                })
                if len(articles) >= MAX_PER_SOURCE:
                    break
        return articles

    return []


# ── 12b. LangChain Blog ──

def fetch_langchain() -> list[dict]:
    """Fetch LangChain blog."""
    xml = _get_html("https://blog.langchain.dev/rss/")
    if xml and ("<item>" in xml or "<entry>" in xml):
        return _parse_rss(xml, "LangChain Blog", _is_relevant_ai_source, MAX_PER_SOURCE)

    # Fallback: try alternate
    xml2 = _get_html("https://blog.langchain.dev/feed/")
    if xml2 and ("<item>" in xml2 or "<entry>" in xml2):
        return _parse_rss(xml2, "LangChain Blog", _is_relevant_ai_source, MAX_PER_SOURCE)

    return []


# ══════════════════════════════════════════════════════════════════════════════
# NEW SOURCES — Agent Frameworks
# ══════════════════════════════════════════════════════════════════════════════

# ── 13a. CrewAI ──

def fetch_crewai() -> list[dict]:
    """Fetch CrewAI updates from GitHub releases."""
    releases = _get_json("https://api.github.com/repos/crewAIInc/crewAI/releases?per_page=5")
    if releases and isinstance(releases, list):
        articles = []
        for rel in releases[:MAX_PER_SOURCE]:
            name = rel.get("name", "") or rel.get("tag_name", "")
            body = rel.get("body", "")
            body_clean = re.sub(r'[#*`\[\]]', '', body)[:200]
            if name:
                articles.append({
                    "source": "CrewAI",
                    "title": f"CrewAI {name}",
                    "url": rel.get("html_url", "https://github.com/crewAIInc/crewAI/releases"),
                    "summary": body_clean,
                })
        return articles
    return []


# ── 13b. AutoGen (Microsoft) ──

def fetch_autogen() -> list[dict]:
    """Fetch AutoGen updates from GitHub releases."""
    releases = _get_json("https://api.github.com/repos/microsoft/autogen/releases?per_page=5")
    if releases and isinstance(releases, list):
        articles = []
        for rel in releases[:MAX_PER_SOURCE]:
            name = rel.get("name", "") or rel.get("tag_name", "")
            body = rel.get("body", "")
            body_clean = re.sub(r'[#*`\[\]]', '', body)[:200]
            if name:
                articles.append({
                    "source": "AutoGen",
                    "title": f"AutoGen {name}",
                    "url": rel.get("html_url", "https://github.com/microsoft/autogen/releases"),
                    "summary": body_clean,
                })
        return articles
    return []


# ── 13c. LangGraph ──

def fetch_langgraph() -> list[dict]:
    """Fetch LangGraph updates from GitHub releases."""
    releases = _get_json("https://api.github.com/repos/langchain-ai/langgraph/releases?per_page=5")
    if releases and isinstance(releases, list):
        articles = []
        for rel in releases[:MAX_PER_SOURCE]:
            name = rel.get("name", "") or rel.get("tag_name", "")
            body = rel.get("body", "")
            body_clean = re.sub(r'[#*`\[\]]', '', body)[:200]
            if name:
                articles.append({
                    "source": "LangGraph",
                    "title": f"LangGraph {name}",
                    "url": rel.get("html_url", "https://github.com/langchain-ai/langgraph/releases"),
                    "summary": body_clean,
                })
        return articles
    return []


# ══════════════════════════════════════════════════════════════════════════════
# Dedup + Cache
# ══════════════════════════════════════════════════════════════════════════════

def _load_seen_urls() -> set:
    cache_file = CACHE_DIR / "seen_urls.json"
    if cache_file.exists():
        try:
            data = json.loads(cache_file.read_text())
            # Only keep URLs from last 24 hours
            cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
            return {u for u, ts in data.items() if ts > cutoff}
        except Exception:
            pass
    return set()


def _save_seen_urls(seen: set):
    cache_file = CACHE_DIR / "seen_urls.json"
    now = datetime.now(timezone.utc).isoformat()
    data = {u: now for u in seen}
    cache_file.write_text(json.dumps(data, indent=2))


# ══════════════════════════════════════════════════════════════════════════════
# Main: Run Intelligence Cycle
# ══════════════════════════════════════════════════════════════════════════════

def run_web_intelligence_cycle() -> int:
    """Fetch all sources, filter, dedup, append to web_intelligence.md.

    Returns count of new insights added.
    """
    now = datetime.now(timezone.utc)
    local_now = datetime.now()
    seen = _load_seen_urls()
    all_articles = []

    # All sources — organized by category
    sources = [
        # ── Original sources ──
        ("Hacker News", fetch_hackernews),
        ("TechCrunch", fetch_techcrunch),
        ("Product Hunt", fetch_producthunt),
        ("NYTimes", fetch_nytimes),
        # ── AI Labs & Products ──
        ("Anthropic", fetch_anthropic),
        ("Claude Updates", fetch_claude_updates),
        ("Claude Code", fetch_claude_code),
        ("OpenAI", fetch_openai),
        ("ChatGPT Updates", fetch_chatgpt_updates),
        # ── Big Tech AI ──
        ("Google AI", fetch_google_ai),
        ("Meta AI", fetch_meta_ai),
        # ── Tech Media ──
        ("The Verge AI", fetch_verge_ai),
        ("MIT Tech Review", fetch_mit_tech_review),
        ("Ars Technica", fetch_ars_technica),
        # ── Newsletters ──
        ("The Batch", fetch_the_batch),
        ("Import AI", fetch_import_ai),
        ("Ben's Bites", fetch_bens_bites),
        # ── Open Source AI ──
        ("Hugging Face", fetch_huggingface),
        ("LangChain", fetch_langchain),
        # ── Agent Frameworks ──
        ("CrewAI", fetch_crewai),
        ("AutoGen", fetch_autogen),
        ("LangGraph", fetch_langgraph),
    ]

    for name, fetcher in sources:
        try:
            articles = fetcher()
            log.info(f"{name}: {len(articles)} relevant articles")
            all_articles.extend(articles)
        except Exception as e:
            log.warning(f"{name} fetch failed: {e}")

    # Dedup against previously seen
    new_articles = []
    for a in all_articles:
        url = a.get("url", "")
        title_key = a.get("title", "").lower().strip()
        if url and url in seen:
            continue
        if url:
            seen.add(url)
        new_articles.append(a)

    _save_seen_urls(seen)

    if not new_articles:
        log.info("No new relevant articles this cycle")
        return 0

    # Append to web_intelligence.md
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)

    # Read existing content or create header
    if not STATE_FILE.exists():
        header = (
            "# Genesis Web Intelligence\n\n"
            "Autonomous web reading — updated every 10 minutes by Genesis agent loop.\n"
            "Sources: Anthropic, Claude, OpenAI, ChatGPT, Google AI, DeepMind, Meta AI, "
            "The Verge, MIT Tech Review, Ars Technica, The Batch, Import AI, Ben's Bites, "
            "Hugging Face, LangChain, CrewAI, AutoGen, LangGraph, "
            "Hacker News, TechCrunch, Product Hunt, NYTimes Tech.\n"
            "Filtered for: Genesis development, agentic AI, personal AI, AI infrastructure, "
            "enterprise AI adoption.\n\n"
            "---\n\n"
        )
        STATE_FILE.write_text(header)

    # Build new section
    lines = []
    lines.append(f"## {local_now.strftime('%Y-%m-%d %H:%M')} scan — {len(new_articles)} new\n")

    for a in new_articles:
        source = a.get("source", "Unknown")
        title = a.get("title", "Untitled")
        url = a.get("url", "")
        summary = a.get("summary", "")
        topic = _tag_topic(title, summary)
        score = a.get("score", "")

        lines.append(f"### [{title}]({url})")
        lines.append(f"**Source:** {source} | **Topic:** {topic}" + (f" | **Score:** {score}" if score else ""))
        if summary:
            lines.append(f"> {summary[:200]}")
        insight = a.get("insight", "")
        if insight:
            lines.append(f"*Genesis angle:* {insight}")
        lines.append("")

    lines.append("---\n")

    # Append
    with open(STATE_FILE, "a") as f:
        f.write("\n".join(lines))

    # Trim file if too long (keep last 700 lines — more sources = more content)
    try:
        content = STATE_FILE.read_text()
        file_lines = content.split("\n")
        if len(file_lines) > 700:
            # Keep header (first 9 lines) + last 688 lines
            header_lines = file_lines[:9]
            tail_lines = file_lines[-688:]
            STATE_FILE.write_text("\n".join(header_lines + ["\n*[Earlier entries trimmed]*\n"] + tail_lines))
    except Exception:
        pass

    log.info(f"Web intelligence: {len(new_articles)} new articles from {len(sources)} sources appended to {STATE_FILE}")
    return len(new_articles)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    count = run_web_intelligence_cycle()
    print(f"Done. {count} new articles added to {STATE_FILE}")
