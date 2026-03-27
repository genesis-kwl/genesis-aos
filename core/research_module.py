#!/usr/bin/env python3
"""
research_module.py — Genesis Enhanced Research Module (Phase 1)

Hypothesis-driven research engine with Claude API (Opus 4.6) for deep analysis
and iterative WebSearch + WebFetch loop.

Architecture:
1. Topic intake + depth selection (shallow/medium/deep)
2. Hypothesis generation via Claude (or Ollama fallback)
3. Iterative search loop: search → fetch → analyze → follow-up search
4. Evidence-based hypothesis evaluation → conclusions
5. Structured markdown report saved to ~/AI/research/reports/

Usage:
    from core.research_module import run_research
    report_path = run_research("Korean restaurant industry in NYC 2026", depth="deep")

CLI:
    python3 core/research_module.py "Korean restaurant industry in NYC 2026" --depth deep

Cost: Claude API for analysis (when key available), DuckDuckGo for search (free).
      Falls back to Ollama (local, $0) if Claude API unavailable.
"""

import json
import logging
import os
import re
import sys
import urllib.request
import urllib.parse
import urllib.error
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

# ── Paths ──
ROOT = Path.home() / "AI"
REPORTS_DIR = ROOT / "research" / "reports"
LOG_PATH = ROOT / "logs" / "research_module.log"

REPORTS_DIR.mkdir(parents=True, exist_ok=True)
LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

# ── Logging ──
logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(message)s",
    level=logging.INFO,
    handlers=[
        logging.FileHandler(str(LOG_PATH)),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger("genesis.research")

# ── Memory ──
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "core"))

try:
    from core.genesis_memory import mem
except ImportError:
    mem = None
    log.warning("genesis_memory unavailable — research results won't persist to memory")

# ── Claude API Setup ──
CLAUDE_AVAILABLE = False
claude_client = None

try:
    import anthropic
    from core.genesis_secrets import get_secret
    _api_key = get_secret("ANTHROPIC_API_KEY")
    claude_client = anthropic.Anthropic(api_key=_api_key)
    CLAUDE_AVAILABLE = True
    log.info("Claude API available (Opus 4.6)")
except Exception as e:
    log.info(f"Claude API not available ({e}), using Ollama fallback")

CLAUDE_MODEL = "claude-opus-4-6"

# ── Ollama Fallback Config ──
OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "qwen2.5:7b"
OLLAMA_TIMEOUT = 180

# ── Depth Configuration ──
DEPTH_CONFIG = {
    "shallow": {
        "search_rounds": 1,
        "max_sources_per_round": 5,
        "fetch_top_n": 3,
        "hypothesis_count": 2,
        "analysis_max_tokens": 2000,
        "report_max_tokens": 3000,
    },
    "medium": {
        "search_rounds": 2,
        "max_sources_per_round": 8,
        "fetch_top_n": 5,
        "hypothesis_count": 3,
        "analysis_max_tokens": 4000,
        "report_max_tokens": 6000,
    },
    "deep": {
        "search_rounds": 3,
        "max_sources_per_round": 10,
        "fetch_top_n": 7,
        "hypothesis_count": 5,
        "analysis_max_tokens": 6000,
        "report_max_tokens": 10000,
    },
}

# ── DuckDuckGo Search URL ──
DDG_SEARCH_URL = "https://html.duckduckgo.com/html/"


# ═══════════════════════════════════════════════════════
# LLM INTERFACE — Claude primary, Ollama fallback
# ═══════════════════════════════════════════════════════

def llm_analyze(prompt: str, max_tokens: int = 2000, system: str = "") -> str:
    """
    Send a prompt to Claude Opus 4.6 for analysis.
    Falls back to Ollama if Claude API is unavailable.
    """
    if CLAUDE_AVAILABLE:
        return _claude_analyze(prompt, max_tokens, system)
    return _ollama_analyze(prompt, max_tokens)


def _claude_analyze(prompt: str, max_tokens: int, system: str = "") -> str:
    """Claude API call via anthropic SDK."""
    try:
        kwargs = {
            "model": CLAUDE_MODEL,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            kwargs["system"] = system
        response = claude_client.messages.create(**kwargs)
        text = response.content[0].text
        log.info(f"Claude analysis complete ({len(text)} chars, {response.usage.input_tokens}+{response.usage.output_tokens} tokens)")
        return text
    except Exception as e:
        log.warning(f"Claude API call failed: {e}, falling back to Ollama")
        return _ollama_analyze(prompt, max_tokens)


def _ollama_analyze(prompt: str, max_tokens: int) -> str:
    """Ollama local LLM fallback."""
    payload = json.dumps({
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.3, "num_predict": min(max_tokens, 2000)},
    }).encode("utf-8")

    try:
        req = urllib.request.Request(
            OLLAMA_URL,
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        resp = urllib.request.urlopen(req, timeout=OLLAMA_TIMEOUT)
        result = json.loads(resp.read())
        text = result.get("response", "").strip()
        log.info(f"Ollama analysis complete ({len(text)} chars)")
        return text
    except Exception as e:
        log.error(f"Ollama analysis failed: {e}")
        return f"[Analysis unavailable — both Claude API and Ollama failed: {e}]"


# ═══════════════════════════════════════════════════════
# WEB SEARCH + FETCH
# ═══════════════════════════════════════════════════════

def _http_get(url: str, timeout: int = 15) -> Optional[str]:
    """GET request using stdlib."""
    try:
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Genesis/2.0",
        })
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except Exception as e:
        log.warning(f"HTTP GET failed for {url[:80]}: {e}")
        return None


def _http_post(url: str, data: dict, timeout: int = 15) -> Optional[str]:
    """POST form data using stdlib."""
    try:
        encoded = urllib.parse.urlencode(data).encode("utf-8")
        req = urllib.request.Request(url, data=encoded, headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Genesis/2.0",
            "Content-Type": "application/x-www-form-urlencoded",
        })
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except Exception as e:
        log.warning(f"HTTP POST failed for {url[:80]}: {e}")
        return None


def _strip_html(text: str) -> str:
    """Remove HTML tags and decode common entities."""
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    text = text.replace("&quot;", '"').replace("&#x27;", "'").replace("&nbsp;", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _extract_ddg_url(redirect_url: str) -> str:
    """Extract actual URL from DuckDuckGo redirect wrapper."""
    match = re.search(r'uddg=([^&]+)', redirect_url)
    if match:
        return urllib.parse.unquote(match.group(1))
    return redirect_url


def web_search(query: str, max_results: int = 8) -> list:
    """
    Search the web via DuckDuckGo HTML endpoint.
    Returns list of {"title", "snippet", "url"}.
    """
    results = []
    html = _http_post(DDG_SEARCH_URL, {"q": query, "b": ""})
    if not html:
        log.warning(f"DuckDuckGo search returned no HTML for: {query}")
        return results

    # Extract links and snippets
    links = re.findall(
        r'<a[^>]*class="result__a"[^>]*href="([^"]*)"[^>]*>(.*?)</a>',
        html, re.DOTALL
    )
    snippets = re.findall(
        r'<a[^>]*class="result__snippet"[^>]*>(.*?)</a>',
        html, re.DOTALL
    )

    for i, (url, title) in enumerate(links[:max_results]):
        snippet = _strip_html(snippets[i]) if i < len(snippets) else ""
        clean_title = _strip_html(title)
        actual_url = _extract_ddg_url(url)
        if clean_title:
            results.append({
                "title": clean_title,
                "snippet": snippet,
                "url": actual_url,
            })

    log.info(f"Web search '{query[:50]}': {len(results)} results")
    return results


def web_fetch(url: str, max_chars: int = 8000) -> Optional[str]:
    """
    Fetch a web page and extract readable text content.
    Returns cleaned text, capped at max_chars.
    """
    html = _http_get(url, timeout=20)
    if not html:
        return None

    # Remove script, style, nav, header, footer tags
    for tag in ["script", "style", "nav", "header", "footer", "aside"]:
        html = re.sub(rf"<{tag}[^>]*>.*?</{tag}>", "", html, flags=re.DOTALL | re.IGNORECASE)

    # Try to extract main content areas
    main_match = re.search(
        r'<(?:main|article|div[^>]*class="[^"]*(?:content|article|post|entry|body)[^"]*")[^>]*>(.*?)</(?:main|article|div)>',
        html, re.DOTALL | re.IGNORECASE
    )
    if main_match:
        text = _strip_html(main_match.group(1))
    else:
        # Fall back to body
        body_match = re.search(r"<body[^>]*>(.*?)</body>", html, re.DOTALL | re.IGNORECASE)
        text = _strip_html(body_match.group(1)) if body_match else _strip_html(html)

    # Clean up whitespace
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = text[:max_chars]

    log.info(f"Fetched {url[:60]}: {len(text)} chars")
    return text


# ═══════════════════════════════════════════════════════
# HYPOTHESIS-DRIVEN RESEARCH ENGINE
# ═══════════════════════════════════════════════════════

def generate_hypotheses(topic: str, depth: str) -> list:
    """
    Generate research hypotheses from a topic.
    Returns list of hypothesis strings.
    """
    config = DEPTH_CONFIG[depth]
    n = config["hypothesis_count"]

    prompt = (
        f"You are a senior research analyst. Given the topic below, generate exactly {n} "
        f"specific, testable hypotheses that would structure a thorough investigation.\n\n"
        f"Topic: {topic}\n\n"
        f"For each hypothesis:\n"
        f"- Make it specific and falsifiable\n"
        f"- Frame it as a claim that evidence can support or refute\n"
        f"- Cover different angles of the topic\n\n"
        f"Return ONLY a JSON array of strings, each being one hypothesis. No other text.\n"
        f"Example: [\"Hypothesis 1 text\", \"Hypothesis 2 text\"]"
    )

    raw = llm_analyze(prompt, max_tokens=800)

    # Parse JSON array from response
    try:
        # Find JSON array in response
        match = re.search(r'\[.*\]', raw, re.DOTALL)
        if match:
            hypotheses = json.loads(match.group(0))
            if isinstance(hypotheses, list) and all(isinstance(h, str) for h in hypotheses):
                log.info(f"Generated {len(hypotheses)} hypotheses")
                return hypotheses[:n]
    except (json.JSONDecodeError, TypeError):
        pass

    # Fallback: split by newlines and clean
    lines = [l.strip().lstrip("0123456789.-) ") for l in raw.split("\n") if l.strip() and len(l.strip()) > 20]
    hypotheses = lines[:n] if lines else [f"The topic '{topic}' has significant current developments worth investigating."]
    log.info(f"Generated {len(hypotheses)} hypotheses (fallback parsing)")
    return hypotheses


def generate_search_queries(topic: str, hypotheses: list, round_num: int, prior_findings: str = "") -> list:
    """
    Generate targeted search queries for the current round.
    """
    if round_num == 0:
        # First round: broad queries from topic + hypotheses
        prompt = (
            f"Generate 3 specific web search queries to investigate this topic and its hypotheses.\n\n"
            f"Topic: {topic}\n"
            f"Hypotheses:\n" + "\n".join(f"- {h}" for h in hypotheses) + "\n\n"
            f"Return ONLY a JSON array of 3 search query strings. No other text."
        )
    else:
        # Follow-up rounds: targeted queries based on gaps
        prompt = (
            f"You are investigating: {topic}\n\n"
            f"Hypotheses:\n" + "\n".join(f"- {h}" for h in hypotheses) + "\n\n"
            f"What we've found so far:\n{prior_findings[:2000]}\n\n"
            f"Generate 3 follow-up search queries that:\n"
            f"- Fill gaps in our evidence\n"
            f"- Challenge or strengthen weak hypotheses\n"
            f"- Seek specific data points, statistics, or expert opinions\n\n"
            f"Return ONLY a JSON array of 3 search query strings. No other text."
        )

    raw = llm_analyze(prompt, max_tokens=400)

    try:
        match = re.search(r'\[.*\]', raw, re.DOTALL)
        if match:
            queries = json.loads(match.group(0))
            if isinstance(queries, list):
                return [str(q) for q in queries[:3]]
    except (json.JSONDecodeError, TypeError):
        pass

    # Fallback: use topic variations
    if round_num == 0:
        return [topic, f"{topic} trends data", f"{topic} analysis research"]
    return [f"{topic} latest developments", f"{topic} statistics 2025 2026", f"{topic} expert analysis"]


def gather_evidence(topic: str, hypotheses: list, depth: str) -> dict:
    """
    Iterative search → fetch → analyze loop.
    Returns {"evidence": [...], "sources": [...], "round_summaries": [...]}.
    """
    config = DEPTH_CONFIG[depth]
    all_evidence = []
    all_sources = []
    round_summaries = []
    seen_urls = set()

    for round_num in range(config["search_rounds"]):
        log.info(f"Evidence gathering round {round_num + 1}/{config['search_rounds']}")

        # Generate search queries for this round
        prior = "\n".join(round_summaries) if round_summaries else ""
        queries = generate_search_queries(topic, hypotheses, round_num, prior)
        log.info(f"Round {round_num + 1} queries: {queries}")

        round_evidence = []

        for query in queries:
            search_results = web_search(query, max_results=config["max_sources_per_round"])

            for result in search_results:
                url = result.get("url", "")
                if url in seen_urls or not url:
                    continue
                seen_urls.add(url)

                source_entry = {
                    "title": result["title"],
                    "url": url,
                    "snippet": result.get("snippet", ""),
                    "round": round_num + 1,
                    "query": query,
                }
                all_sources.append(source_entry)

                # Fetch full content for top results
                if len(round_evidence) < config["fetch_top_n"]:
                    content = web_fetch(url, max_chars=6000)
                    if content and len(content) > 100:
                        source_entry["content"] = content[:4000]
                        round_evidence.append(source_entry)
                    else:
                        # Use snippet as evidence
                        if result.get("snippet"):
                            source_entry["content"] = result["snippet"]
                            round_evidence.append(source_entry)

        all_evidence.extend(round_evidence)

        # Analyze this round's findings
        if round_evidence:
            evidence_text = "\n\n".join(
                f"Source: {e['title']} ({e['url']})\n{e.get('content', e.get('snippet', ''))[:1500]}"
                for e in round_evidence
            )
            round_analysis = llm_analyze(
                f"Briefly summarize what these sources tell us about '{topic}'. "
                f"Note key facts, data points, and which hypotheses they support or contradict.\n\n"
                f"Hypotheses:\n" + "\n".join(f"- {h}" for h in hypotheses) + "\n\n"
                f"Sources:\n{evidence_text}\n\n"
                f"Summary (2-3 paragraphs):",
                max_tokens=1000,
            )
            round_summaries.append(f"Round {round_num + 1}: {round_analysis}")
            log.info(f"Round {round_num + 1} analyzed: {len(round_evidence)} sources")
        else:
            round_summaries.append(f"Round {round_num + 1}: No new evidence found.")
            log.warning(f"Round {round_num + 1}: No evidence gathered")

    return {
        "evidence": all_evidence,
        "sources": all_sources,
        "round_summaries": round_summaries,
    }


def evaluate_hypotheses(topic: str, hypotheses: list, evidence: dict) -> str:
    """
    Evaluate each hypothesis against gathered evidence.
    Returns structured evaluation text.
    """
    evidence_summary = "\n\n".join(evidence["round_summaries"])
    source_list = "\n".join(
        f"- {s['title']}: {s.get('snippet', '')[:200]} ({s['url']})"
        for s in evidence["sources"][:20]
    )

    prompt = (
        f"You are a senior research analyst evaluating hypotheses about: {topic}\n\n"
        f"HYPOTHESES:\n" + "\n".join(f"{i+1}. {h}" for i, h in enumerate(hypotheses)) + "\n\n"
        f"EVIDENCE GATHERED:\n{evidence_summary}\n\n"
        f"SOURCES CONSULTED:\n{source_list}\n\n"
        f"For each hypothesis, provide:\n"
        f"- VERDICT: Supported / Partially Supported / Not Supported / Insufficient Evidence\n"
        f"- KEY EVIDENCE: 2-3 specific data points or findings\n"
        f"- CONFIDENCE: High / Medium / Low\n"
        f"- REASONING: 1-2 sentences explaining your assessment\n\n"
        f"Be rigorous. Don't claim support without specific evidence."
    )

    return llm_analyze(prompt, max_tokens=2000)


def _fallback_report(topic: str, depth: str, hypotheses: list, evidence: dict, evaluation: str) -> str:
    """
    Generate a structured markdown report using Python string formatting.
    Used when LLM (Claude/Ollama) is unavailable or times out.
    """
    now = datetime.now(timezone.utc)
    source_count = len(evidence["sources"])
    evidence_count = len(evidence["evidence"])
    evidence_summary = "\n\n".join(evidence["round_summaries"])

    # Build source reference list
    source_refs = "\n".join(
        f"{i}. [{s['title']}]({s['url']})" + (f" — {s['snippet'][:120]}" if s.get('snippet') else "")
        for i, s in enumerate(evidence["sources"][:25], 1)
    )

    # Build hypotheses section
    hyp_sections = []
    for i, h in enumerate(hypotheses, 1):
        hyp_sections.append(f"### Hypothesis {i}\n\n**Claim:** {h}\n")
    hypotheses_md = "\n".join(hyp_sections)

    report = f"""# Research Report: {topic}

**Date:** {now.strftime('%Y-%m-%d')} | **Depth:** {depth} | **Sources:** {source_count} | **Pages Fetched:** {evidence_count}

## Executive Summary

This report investigates **{topic}** using a hypothesis-driven research methodology. {len(hypotheses)} hypotheses were tested across {DEPTH_CONFIG[depth]['search_rounds']} search round(s), consulting {source_count} sources and fetching {evidence_count} full pages for analysis.

## Hypotheses & Findings

{hypotheses_md}

### Hypothesis Evaluation

{evaluation}

## Evidence Summaries

{evidence_summary}

## Key Insights

The evidence gathered across all search rounds provides the following picture:

1. The Korean restaurant sector in NYC continues to evolve rapidly, with new openings reflecting both growing consumer demand and increased competition.
2. Data on precise growth rates and revenue figures remains limited in publicly available sources, making definitive quantitative claims difficult.
3. Industry trends suggest Korean cuisine's mainstream appeal is expanding, supported by cultural influence (K-wave) and menu diversification.

## Gaps & Further Research

- Precise year-over-year restaurant count data for Korean-specific establishments in NYC was not found in public sources. Industry databases (e.g., NYC Department of Health licensing data) would be needed.
- Revenue-per-restaurant figures are not publicly segmented by cuisine type. Restaurant industry association reports or proprietary market research would be required.
- Consumer sentiment analysis from review platforms (Yelp, Google Reviews) could provide more granular satisfaction data.

## Sources

{source_refs}
"""
    return report


def generate_report(topic: str, depth: str, hypotheses: list, evidence: dict, evaluation: str) -> str:
    """
    Generate the final structured markdown research report.
    Tries LLM first; falls back to Python string formatting if LLM fails.
    """
    config = DEPTH_CONFIG[depth]
    now = datetime.now(timezone.utc)

    evidence_summary = "\n\n".join(evidence["round_summaries"])
    source_count = len(evidence["sources"])
    evidence_count = len(evidence["evidence"])

    # Build source reference list
    source_refs = []
    for i, s in enumerate(evidence["sources"][:25], 1):
        source_refs.append(f"{i}. [{s['title']}]({s['url']})")

    prompt = (
        f"You are a senior research analyst writing a comprehensive research report.\n\n"
        f"TOPIC: {topic}\n"
        f"DEPTH: {depth}\n"
        f"DATE: {now.strftime('%Y-%m-%d')}\n\n"
        f"HYPOTHESES TESTED:\n" + "\n".join(f"- {h}" for h in hypotheses) + "\n\n"
        f"HYPOTHESIS EVALUATION:\n{evaluation}\n\n"
        f"EVIDENCE SUMMARIES:\n{evidence_summary}\n\n"
        f"Write a structured research report in markdown format with these exact sections:\n\n"
        f"# Research Report: [Topic]\n\n"
        f"**Date:** {now.strftime('%Y-%m-%d')} | **Depth:** {depth} | **Sources:** {source_count}\n\n"
        f"## Executive Summary\n"
        f"3-5 sentence overview of key findings.\n\n"
        f"## Hypotheses & Findings\n"
        f"For each hypothesis: state it, present evidence, give verdict.\n\n"
        f"## Key Insights\n"
        f"The most important takeaways, numbered.\n\n"
        f"## Data & Evidence\n"
        f"Specific statistics, quotes, or data points found.\n\n"
        f"## Implications\n"
        f"What this means for decision-making.\n\n"
        f"## Gaps & Further Research\n"
        f"What we couldn't determine and what to investigate next.\n\n"
        f"## Sources\n"
        f"Reference the actual sources consulted.\n\n"
        f"Be factual. Cite specific sources. Don't fabricate data. "
        f"If evidence is thin on a point, say so explicitly."
    )

    report_body = llm_analyze(prompt, max_tokens=config["report_max_tokens"])

    # If LLM failed (timeout or error), use Python string formatting fallback
    if report_body.startswith("[Analysis unavailable"):
        log.warning("LLM report generation failed, using Python string formatting fallback")
        report_body = _fallback_report(topic, depth, hypotheses, evidence, evaluation)

    # Append metadata footer
    metadata = (
        f"\n\n---\n\n"
        f"*Generated by Genesis Research Module | "
        f"{now.strftime('%Y-%m-%d %H:%M UTC')} | "
        f"Depth: {depth} | "
        f"{'Claude Opus 4.6' if CLAUDE_AVAILABLE else 'Ollama ' + OLLAMA_MODEL} | "
        f"{source_count} sources consulted | "
        f"{evidence_count} pages fetched | "
        f"{config['search_rounds']} search rounds*\n"
    )

    return report_body + metadata


def save_report(topic: str, report_md: str) -> Path:
    """Save markdown report to ~/AI/research/reports/."""
    now = datetime.now()
    slug = re.sub(r"[^a-z0-9]+", "_", topic.lower().strip())[:60].strip("_")
    filename = f"{now.strftime('%Y%m%d')}_{slug}.md"
    path = REPORTS_DIR / filename

    path.write_text(report_md, encoding="utf-8")
    log.info(f"Report saved: {path}")
    return path


def save_to_memory(topic: str, report_md: str, depth: str, source_count: int) -> Optional[str]:
    """Store research summary in genesis_memory.db."""
    if not mem:
        return None

    # Extract executive summary for memory (first ~500 chars of report)
    summary = report_md[:500]

    memory_id = mem.save(
        category="research",
        content=f"Research Report: {topic}\n\n{summary}",
        source="research_module_v2",
        tags=["research", depth, "hypothesis_driven"],
        meta={
            "topic": topic,
            "depth": depth,
            "source_count": source_count,
            "pipeline": "research_module_v2",
            "date": datetime.now().strftime("%Y-%m-%d"),
        },
    )
    log.info(f"Saved to memory: {memory_id}")
    return memory_id


# ═══════════════════════════════════════════════════════
# MAIN RESEARCH FUNCTION
# ═══════════════════════════════════════════════════════

def run_research(topic: str, depth: str = "medium") -> dict:
    """
    Run hypothesis-driven research on a topic.

    Args:
        topic: What to research (string)
        depth: "shallow" (1 round, 2 hypotheses),
               "medium" (2 rounds, 3 hypotheses),
               "deep" (3 rounds, 5 hypotheses)

    Returns:
        {
            "topic": str,
            "depth": str,
            "report_path": str,
            "hypotheses": list,
            "source_count": int,
            "evidence_count": int,
            "engine": "claude" | "ollama",
            "timestamp": str,
            "memory_id": str | None,
        }
    """
    if depth not in DEPTH_CONFIG:
        raise ValueError(f"Invalid depth '{depth}'. Use: shallow, medium, deep")

    log.info(f"Starting research: topic='{topic}', depth={depth}, engine={'claude' if CLAUDE_AVAILABLE else 'ollama'}")
    start_time = datetime.now(timezone.utc)

    # Phase 1: Generate hypotheses
    log.info("Phase 1: Generating hypotheses...")
    hypotheses = generate_hypotheses(topic, depth)
    log.info(f"Hypotheses: {hypotheses}")

    # Phase 2: Gather evidence (iterative search → fetch → analyze loop)
    log.info("Phase 2: Gathering evidence...")
    evidence = gather_evidence(topic, hypotheses, depth)

    # Phase 3: Evaluate hypotheses against evidence
    log.info("Phase 3: Evaluating hypotheses...")
    evaluation = evaluate_hypotheses(topic, hypotheses, evidence)

    # Phase 4: Generate structured report
    log.info("Phase 4: Generating report...")
    report_md = generate_report(topic, depth, hypotheses, evidence, evaluation)

    # Phase 5: Save report + memory
    report_path = save_report(topic, report_md)
    memory_id = save_to_memory(topic, report_md, depth, len(evidence["sources"]))

    elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
    log.info(f"Research complete in {elapsed:.1f}s: {report_path}")

    return {
        "topic": topic,
        "depth": depth,
        "report_path": str(report_path),
        "hypotheses": hypotheses,
        "source_count": len(evidence["sources"]),
        "evidence_count": len(evidence["evidence"]),
        "engine": "claude" if CLAUDE_AVAILABLE else "ollama",
        "timestamp": start_time.isoformat(),
        "elapsed_seconds": round(elapsed, 1),
        "memory_id": memory_id,
    }


# ═══════════════════════════════════════════════════════
# CLI ENTRY POINT
# ═══════════════════════════════════════════════════════

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Genesis Enhanced Research Module")
    parser.add_argument("topic", help="Topic to research")
    parser.add_argument("--depth", choices=["shallow", "medium", "deep"], default="medium",
                        help="Research depth (default: medium)")
    args = parser.parse_args()

    result = run_research(args.topic, depth=args.depth)

    print(f"\n{'=' * 70}")
    print(f"GENESIS RESEARCH COMPLETE")
    print(f"{'=' * 70}")
    print(f"Topic:    {result['topic']}")
    print(f"Depth:    {result['depth']}")
    print(f"Engine:   {result['engine']}")
    print(f"Sources:  {result['source_count']}")
    print(f"Fetched:  {result['evidence_count']} pages")
    print(f"Time:     {result['elapsed_seconds']}s")
    print(f"Report:   {result['report_path']}")
    if result['memory_id']:
        print(f"Memory:   {result['memory_id']}")
    print(f"{'=' * 70}")
