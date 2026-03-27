#!/usr/bin/env python3
"""
research_pipeline_daily.py — Genesis Proactive Research Intelligence

Daily pipeline that fetches AI industry news, summarizes locally via Ollama,
and writes to genesis_memory.db. Zero Claude tokens.

Schedule: 7:30 AM ET daily (before Genesis Daily at 8:30 AM)
Run manually: python3 tools/research_pipeline_daily.py

Cost: $0. All local. Python HTTP + Ollama qwen2.5:7b + SQLite.
"""

import json
import logging
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path

# -- Paths --
ROOT = Path.home() / "AI"
LOG_PATH = ROOT / "logs" / "research_pipeline.log"
LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

# -- Logging --
logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(message)s",
    level=logging.INFO,
    handlers=[
        logging.FileHandler(str(LOG_PATH)),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger("research_pipeline")

# -- Memory --
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "core"))

try:
    from core.genesis_memory import mem
except ImportError:
    log.error("Cannot import genesis_memory. Is CoreAOS set up?")
    sys.exit(1)

# -- Config --
OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "qwen2.5:7b"
OLLAMA_TIMEOUT = 30  # seconds per summary

KEYWORDS = [
    # Core AI
    "ai agent", "agentic", "personal ai", "sovereign ai", "local-first ai",
    "claude", "anthropic", "openai", "gpt-5", "gpt-4", "gemini",
    "solo founder", "session continuity", "langchain", "crewai", "autogen",
    "mcp server", "model context protocol", "tool use", "function calling",
    "ai assistant", "ai copilot", "ai os", "autonomous agent",
    "local llm", "ollama", "llama", "mistral", "qwen",
    # Competitor signals
    "cursor", "windsurf", "replit", "codeium", "copilot",
    "openclaw", "cody", "sourcegraph", "tabnine",
    # VX market — context/memory/continuity
    "ai memory", "conversation history", "context window", "long context",
    "session persistence", "chat history", "ai companion", "ai relationship",
    "thinking continuity", "knowledge management ai",
    # Restaurant/client industry
    "restaurant technology", "restaurant ai", "toast pos", "square restaurant",
    "food delivery tech", "restaurant automation", "hospitality tech",
    # Korean tech
    "naver ai", "kakao ai", "samsung ai", "korean startup", "k-startup",
]

# Domain classification for sources
DOMAIN_AI_INDUSTRY = "ai_industry"
DOMAIN_COMPETITOR = "competitor"
DOMAIN_CLIENT_INDUSTRY = "client_industry"
DOMAIN_VX_MARKET = "vx_market"
DOMAIN_KOREAN_TECH = "korean_tech"
DOMAIN_GENERAL = "general"

# RSS/Atom/API sources — expanded 2026-03-23
SOURCES = [
    # ── AI Industry ──────────────────────────────────────────────
    {"name": "TechCrunch AI", "url": "https://techcrunch.com/category/artificial-intelligence/feed/", "type": "rss", "domain": DOMAIN_AI_INDUSTRY},
    {"name": "OpenAI Blog", "url": "https://openai.com/blog/rss.xml", "type": "rss", "domain": DOMAIN_AI_INDUSTRY},
    {"name": "Anthropic Blog", "url": "https://www.anthropic.com/rss.xml", "type": "rss", "domain": DOMAIN_AI_INDUSTRY},
    {"name": "Google DeepMind Blog", "url": "https://deepmind.google/blog/rss.xml", "type": "rss", "domain": DOMAIN_AI_INDUSTRY},
    {"name": "The Verge AI", "url": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", "type": "rss", "domain": DOMAIN_AI_INDUSTRY},
    {"name": "Nvidia AI Blog", "url": "https://blogs.nvidia.com/feed/", "type": "rss", "domain": DOMAIN_AI_INDUSTRY},
    {"name": "ArXiv cs.AI", "url": "http://export.arxiv.org/rss/cs.AI", "type": "rss", "domain": DOMAIN_AI_INDUSTRY},
    {"name": "ArXiv cs.MA", "url": "http://export.arxiv.org/rss/cs.MA", "type": "rss", "domain": DOMAIN_AI_INDUSTRY},

    # ── Competitor Tracking ──────────────────────────────────────
    {"name": "Cursor Blog", "url": "https://www.cursor.com/blog/rss.xml", "type": "rss", "domain": DOMAIN_COMPETITOR},
    {"name": "Replit Blog", "url": "https://blog.replit.com/feed.xml", "type": "rss", "domain": DOMAIN_COMPETITOR},
    {"name": "OpenClaw GitHub", "url": "https://github.com/openclaw/openclaw/releases.atom", "type": "atom", "domain": DOMAIN_COMPETITOR},
    {"name": "LangChain Releases", "url": "https://github.com/langchain-ai/langchain/releases.atom", "type": "atom", "domain": DOMAIN_COMPETITOR},
    {"name": "CrewAI Releases", "url": "https://github.com/crewAIInc/crewAI/releases.atom", "type": "atom", "domain": DOMAIN_COMPETITOR},
    {"name": "AutoGen Releases", "url": "https://github.com/microsoft/autogen/releases.atom", "type": "atom", "domain": DOMAIN_COMPETITOR},

    # ── Client Industries (Restaurant/Hospitality — Jackson) ────
    {"name": "Nations Restaurant News", "url": "https://www.nrn.com/rss.xml", "type": "rss", "domain": DOMAIN_CLIENT_INDUSTRY},
    {"name": "Restaurant Business Online", "url": "https://www.restaurantbusinessonline.com/rss.xml", "type": "rss", "domain": DOMAIN_CLIENT_INDUSTRY},
    {"name": "Toast Blog", "url": "https://pos.toasttab.com/blog/rss.xml", "type": "rss", "domain": DOMAIN_CLIENT_INDUSTRY},
    {"name": "Hospitality Tech", "url": "https://hospitalitytech.com/rss.xml", "type": "rss", "domain": DOMAIN_CLIENT_INDUSTRY},

    # ── VX Market (AI user communities) ──────────────────────────
    {"name": "Hacker News", "url": "HN_API", "type": "hn", "domain": DOMAIN_VX_MARKET},
    {"name": "Product Hunt", "url": "https://www.producthunt.com/feed", "type": "rss", "domain": DOMAIN_VX_MARKET},
    {"name": "Reddit r/ChatGPT", "url": "https://www.reddit.com/r/ChatGPT/.rss", "type": "rss", "domain": DOMAIN_VX_MARKET},
    {"name": "Reddit r/ClaudeAI", "url": "https://www.reddit.com/r/ClaudeAI/.rss", "type": "rss", "domain": DOMAIN_VX_MARKET},
    {"name": "Reddit r/LocalLLaMA", "url": "https://www.reddit.com/r/LocalLLaMA/.rss", "type": "rss", "domain": DOMAIN_VX_MARKET},

    # ── Korean Tech/Business ─────────────────────────────────────
    {"name": "Korea Herald Tech", "url": "http://www.koreaherald.com/rss/028.xml", "type": "rss", "domain": DOMAIN_KOREAN_TECH},
    {"name": "Yonhap Tech", "url": "https://en.yna.co.kr/RSS/science.xml", "type": "rss", "domain": DOMAIN_KOREAN_TECH},
]

# -- Fetch helpers --

def _http_get(url, timeout=15):
    """GET with User-Agent. Returns bytes or None."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Genesis/1.0"})
        resp = urllib.request.urlopen(req, timeout=timeout)
        return resp.read()
    except Exception as e:
        log.warning(f"HTTP GET failed: {url}: {e}")
        return None


def fetch_rss(source):
    """Parse RSS/Atom feed. Returns list of {title, description, link, source}."""
    data = _http_get(source["url"])
    if not data:
        return []

    items = []
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        log.warning(f"XML parse error for {source['name']}: {e}")
        return []

    # RSS 2.0: channel/item
    ns = {"atom": "http://www.w3.org/2005/Atom", "dc": "http://purl.org/dc/elements/1.1/"}
    rss_items = root.findall(".//item")
    if rss_items:
        for item in rss_items[:15]:  # cap per source
            title = (item.findtext("title") or "").strip()
            desc = (item.findtext("description") or "").strip()
            link = (item.findtext("link") or "").strip()
            if title:
                items.append({"title": title, "description": _strip_html(desc)[:500], "link": link, "source": source["name"]})
        return items

    # Atom: entry
    entries = root.findall("atom:entry", ns) or root.findall("{http://www.w3.org/2005/Atom}entry")
    if not entries:
        # Try without namespace
        entries = root.findall(".//entry")
    for entry in entries[:15]:
        title = ""
        desc = ""
        link = ""
        for child in entry:
            tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
            if tag == "title":
                title = (child.text or "").strip()
            elif tag == "summary" or tag == "content":
                desc = (child.text or "").strip()
            elif tag == "link":
                link = child.get("href", "")
        if title:
            items.append({"title": title, "description": _strip_html(desc)[:500], "link": link, "source": source["name"]})

    return items


def fetch_hn():
    """Fetch Hacker News top stories, keyword-filtered. Returns items."""
    data = _http_get("https://hacker-news.firebaseio.com/v0/topstories.json")
    if not data:
        return []

    try:
        story_ids = json.loads(data)[:100]  # top 100
    except (json.JSONDecodeError, TypeError):
        return []

    items = []
    for sid in story_ids:
        story_data = _http_get(f"https://hacker-news.firebaseio.com/v0/item/{sid}.json")
        if not story_data:
            continue
        try:
            story = json.loads(story_data)
        except (json.JSONDecodeError, TypeError):
            continue

        title = story.get("title", "")
        score = story.get("score", 0)
        url = story.get("url", "")

        # Only high-scoring stories
        if score < 50:
            continue

        # Keyword filter on title
        title_lower = title.lower()
        if any(kw in title_lower for kw in KEYWORDS):
            items.append({
                "title": title,
                "description": f"HN score: {score}. {url}",
                "link": f"https://news.ycombinator.com/item?id={sid}",
                "source": "Hacker News",
            })

        if len(items) >= 10:
            break

    return items


def _strip_html(text):
    """Remove HTML tags."""
    return re.sub(r"<[^>]+>", "", text).strip()


# -- Keyword filtering --

def is_relevant(item):
    """Check if item matches any keyword."""
    text = (item.get("title", "") + " " + item.get("description", "")).lower()
    return any(kw in text for kw in KEYWORDS)


# -- Ollama summarization --

def summarize(title, description):
    """Summarize via Ollama qwen2.5:7b. Returns 2-3 sentence summary or None."""
    prompt = (
        f"Summarize this news item in 2-3 concise sentences. "
        f"Focus on what happened and why it matters for AI agents and personal AI.\n\n"
        f"Title: {title}\n"
        f"Description: {description[:400]}\n\n"
        f"Summary:"
    )

    payload = json.dumps({
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.3, "num_predict": 150},
    }).encode("utf-8")

    try:
        req = urllib.request.Request(
            OLLAMA_URL,
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        resp = urllib.request.urlopen(req, timeout=OLLAMA_TIMEOUT)
        result = json.loads(resp.read())
        return result.get("response", "").strip()
    except Exception as e:
        log.warning(f"Ollama summarization failed: {e}")
        return None


# -- Auto-categorize topic --

def auto_topic(title, description, source_domain=None):
    """Classify topic using source domain + keyword heuristics."""
    text = (title + " " + description).lower()

    # Source domain gives strong signal
    if source_domain == DOMAIN_COMPETITOR:
        return "competitive"
    if source_domain == DOMAIN_CLIENT_INDUSTRY:
        return "client_industry"
    if source_domain == DOMAIN_KOREAN_TECH:
        return "korean_tech"

    # Keyword fallback for mixed-domain sources
    if any(w in text for w in ["langchain", "crewai", "autogen", "cursor", "replit", "windsurf", "copilot", "openclaw"]):
        return "competitive"
    if any(w in text for w in ["arxiv", "paper", "research", "model", "benchmark", "training"]):
        return "technology"
    if any(w in text for w in ["funding", "acquisition", "valuation", "market", "revenue", "ipo"]):
        return "market"
    if any(w in text for w in ["vulnerability", "safety", "alignment", "regulation", "policy"]):
        return "security"
    if any(w in text for w in ["restaurant", "hospitality", "food delivery", "toast pos"]):
        return "client_industry"
    if any(w in text for w in ["context window", "session", "memory", "continuity", "companion", "personal ai"]):
        return "vx_market"
    return "industry"


# -- Dedup --

def _recent_titles():
    """Get titles from today's research entries to avoid duplicates."""
    try:
        entries = mem.recent(50, category="research")
        today = datetime.now().strftime("%Y-%m-%d")
        return {
            e["content"].split("\n")[0].lower()
            for e in entries
            if e.get("created_at", "").startswith(today)
        }
    except Exception:
        return set()


# -- Cross-referencing logic --

# Maps domain findings to Genesis impact areas
CROSS_REF_RULES = {
    # If an AI industry item mentions these terms, link to VX competitive position
    "vx_relevance": ["context", "memory", "session", "continuity", "companion", "personal ai",
                     "chat history", "knowledge", "recall", "persistence"],
    # If a competitor item mentions these, link to Genesis roadmap
    "genesis_impact": ["agent", "autonomous", "orchestrat", "mcp", "tool use", "local-first",
                       "self-improv", "code generation", "dispatch"],
    # If a client industry item mentions these, link to client opportunity
    "client_opportunity": ["ai", "automat", "digital", "tech", "software", "platform",
                           "online ordering", "analytics", "data"],
}


def cross_reference(stored_items):
    """
    After all items are stored, run a cross-referencing pass.
    Connects findings across domains and stores cross-reference entries.

    stored_items: list of dicts with keys: title, topic, domain, link, summary
    Returns: number of cross-references created.
    """
    if len(stored_items) < 2:
        return 0

    # Group items by domain
    by_domain = {}
    for item in stored_items:
        d = item.get("domain", DOMAIN_GENERAL)
        by_domain.setdefault(d, []).append(item)

    xrefs = []

    for item in stored_items:
        title_lower = (item["title"] + " " + item.get("summary", "")).lower()
        links = []

        # Check VX relevance
        if item.get("domain") != DOMAIN_VX_MARKET:
            if any(term in title_lower for term in CROSS_REF_RULES["vx_relevance"]):
                links.append("vx_competitive_position")

        # Check Genesis roadmap impact
        if item.get("domain") != DOMAIN_GENERAL:
            if any(term in title_lower for term in CROSS_REF_RULES["genesis_impact"]):
                links.append("genesis_roadmap_impact")

        # Check client opportunity
        if item.get("domain") == DOMAIN_CLIENT_INDUSTRY:
            if any(term in title_lower for term in CROSS_REF_RULES["client_opportunity"]):
                links.append("client_opportunity")

        # Find related items in other domains by keyword overlap
        item_words = set(re.findall(r'\b[a-z]{4,}\b', title_lower))
        related_titles = []
        for other in stored_items:
            if other["title"] == item["title"]:
                continue
            if other.get("domain") == item.get("domain"):
                continue
            other_words = set(re.findall(r'\b[a-z]{4,}\b',
                              (other["title"] + " " + other.get("summary", "")).lower()))
            overlap = item_words & other_words - {"that", "this", "with", "from", "have", "been", "will", "about", "more", "their", "which", "would", "could", "should", "into", "some"}
            if len(overlap) >= 3:
                related_titles.append(other["title"][:80])

        if links or related_titles:
            xrefs.append({
                "source_title": item["title"],
                "source_domain": item.get("domain", ""),
                "impact_areas": links,
                "related_across_domains": related_titles[:3],
            })

    # Store cross-references as a single memory entry
    xref_count = 0
    if xrefs:
        today = datetime.now().strftime("%Y-%m-%d")
        xref_content = f"Cross-Domain Intelligence Links — {today}\n\n"
        for xr in xrefs:
            xref_content += f"• [{xr['source_domain']}] {xr['source_title'][:80]}\n"
            if xr["impact_areas"]:
                xref_content += f"  → Impact: {', '.join(xr['impact_areas'])}\n"
            if xr["related_across_domains"]:
                xref_content += f"  → Related: {'; '.join(xr['related_across_domains'])}\n"
            xref_content += "\n"

        try:
            mem.save(
                category="research",
                content=xref_content[:4000],
                source="research_pipeline",
                tags=["research", "cross_reference", "intelligence_links"],
                meta={
                    "pipeline": "research_daily_xref",
                    "date": today,
                    "xref_count": len(xrefs),
                },
            )
            xref_count = len(xrefs)
            log.info(f"  Cross-references stored: {xref_count} links across domains")
        except Exception as e:
            log.error(f"  Failed to store cross-references: {e}")

    return xref_count


# -- Main pipeline --

def run():
    """Fetch → filter → summarize → store → cross-reference."""
    log.info("=" * 60)
    log.info(f"Research pipeline starting at {datetime.now().isoformat()}")
    log.info(f"Sources: {len(SOURCES)} feeds across {len(set(s['domain'] for s in SOURCES))} domains")

    existing_titles = _recent_titles()
    all_items = []

    # Fetch from all sources, carrying domain metadata
    for source in SOURCES:
        try:
            if source["type"] == "hn":
                items = fetch_hn()
            else:
                items = fetch_rss(source)
            # Tag each item with its source domain
            for item in items:
                item["domain"] = source.get("domain", DOMAIN_GENERAL)
            log.info(f"  {source['name']}: {len(items)} items fetched")
            all_items.extend(items)
        except Exception as e:
            log.error(f"  {source['name']}: fetch error: {e}")

    log.info(f"Total fetched: {len(all_items)}")

    # Filter for relevance
    # Client industry and Korean tech items bypass keyword filter — they're domain-relevant by definition
    passthrough_domains = {DOMAIN_CLIENT_INDUSTRY, DOMAIN_KOREAN_TECH, DOMAIN_COMPETITOR}
    relevant = []
    for item in all_items:
        if item.get("domain") in passthrough_domains:
            relevant.append(item)
        elif item["source"] == "Hacker News":
            relevant.append(item)  # HN already keyword-filtered in fetch
        elif is_relevant(item):
            relevant.append(item)
    log.info(f"Relevant after keyword filter: {len(relevant)}")

    # Dedup against today's existing entries
    fresh = []
    for item in relevant:
        title_key = item["title"].lower().strip()
        if title_key not in existing_titles:
            fresh.append(item)
            existing_titles.add(title_key)
    log.info(f"Fresh (not already stored today): {len(fresh)}")

    # Summarize and store
    stored = 0
    stored_items = []  # track for cross-referencing
    for item in fresh:
        title = item["title"]
        desc = item.get("description", "")
        source_name = item["source"]
        link = item.get("link", "")
        domain = item.get("domain", DOMAIN_GENERAL)

        summary = summarize(title, desc)
        if not summary:
            summary = f"{title}. {desc[:200]}" if desc else title

        topic = auto_topic(title, desc, source_domain=domain)

        content = f"{title}\n{summary}"
        tags = ["research", topic, domain, source_name.lower().replace(" ", "_")]
        meta = {
            "feed": source_name,
            "url": link,
            "topic": topic,
            "domain": domain,
            "pipeline": "research_daily",
            "date": datetime.now().strftime("%Y-%m-%d"),
        }

        try:
            mem.save(
                category="research",
                content=content,
                source="research_pipeline",
                tags=tags,
                meta=meta,
            )
            stored += 1
            stored_items.append({
                "title": title,
                "summary": summary,
                "topic": topic,
                "domain": domain,
                "link": link,
            })
            log.info(f"  Stored: [{domain}/{topic}] {title[:80]}")
        except Exception as e:
            log.error(f"  Failed to store: {title[:60]}: {e}")

    log.info(f"Pipeline phase 1 complete. {stored} entries stored to genesis_memory.db")

    # Cross-referencing pass
    log.info("Running cross-domain referencing pass...")
    xref_count = cross_reference(stored_items)

    log.info(f"Pipeline complete. {stored} entries + {xref_count} cross-references.")
    log.info("=" * 60)
    return {"stored": stored, "cross_references": xref_count}


if __name__ == "__main__":
    result = run()
    if isinstance(result, dict):
        log.info(f"Result: {result}")
    else:
        log.info(f"Stored: {result}")
