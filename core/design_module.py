#!/usr/bin/env python3
"""
design_module.py — Genesis Design Module (Phase 1)

Design intelligence engine: Figma MCP integration, reference DB, brief parsing.

Architecture:
1. Figma MCP bridge — call get_metadata, get_screenshot, get_design_context
2. Reference DB — curated design principles from top companies
3. Brief parser — natural language → structured brief (industry, audience, tone, constraints)

Usage:
    from core.design_module import parse_brief, load_references, figma_bridge

CLI:
    python3 core/design_module.py brief "A clean SaaS dashboard for fintech founders"
    python3 core/design_module.py references
    python3 core/design_module.py figma-test <file_key>
"""

import json
import logging
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

# ── Paths ──
ROOT = Path.home() / "AI"
DESIGN_DIR = ROOT / "design"
REFERENCES_PATH = DESIGN_DIR / "references.json"
BRIEFS_DIR = DESIGN_DIR / "briefs"
LOG_PATH = ROOT / "logs" / "design_module.log"

DESIGN_DIR.mkdir(parents=True, exist_ok=True)
BRIEFS_DIR.mkdir(parents=True, exist_ok=True)
LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

# ── Logging ──
logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(message)s",
    level=logging.INFO,
    handlers=[
        logging.FileHandler(LOG_PATH),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger("design_module")


# ═══════════════════════════════════════════════════════════════════
# Section 1: Figma MCP Bridge
# ═══════════════════════════════════════════════════════════════════

class FigmaBridge:
    """
    Bridge to Figma via MCP tools.

    In Claude Code context, Figma MCP tools are called directly via the
    MCP server. This class provides the interface contract and handles
    URL parsing for file keys and node IDs.
    """

    @staticmethod
    def parse_figma_url(url: str) -> dict:
        """
        Extract fileKey and nodeId from a Figma URL.

        Supports:
        - figma.com/design/:fileKey/:fileName?node-id=:nodeId
        - figma.com/design/:fileKey/branch/:branchKey/:fileName
        - figma.com/make/:makeFileKey/:makeFileName
        - figma.com/board/:fileKey/:fileName (FigJam)
        """
        result = {"file_key": None, "node_id": None, "type": "design"}

        if not url or "figma.com" not in url:
            return result

        # Board (FigJam)
        board_match = re.search(r"figma\.com/board/([A-Za-z0-9]+)", url)
        if board_match:
            result["file_key"] = board_match.group(1)
            result["type"] = "figjam"
            return result

        # Make
        make_match = re.search(r"figma\.com/make/([A-Za-z0-9]+)", url)
        if make_match:
            result["file_key"] = make_match.group(1)
            result["type"] = "make"
            return result

        # Design with branch
        branch_match = re.search(
            r"figma\.com/design/[A-Za-z0-9]+/branch/([A-Za-z0-9]+)", url
        )
        if branch_match:
            result["file_key"] = branch_match.group(1)
        else:
            # Standard design URL
            design_match = re.search(r"figma\.com/design/([A-Za-z0-9]+)", url)
            if design_match:
                result["file_key"] = design_match.group(1)

        # Node ID from query params
        node_match = re.search(r"node-id=([0-9]+-[0-9]+)", url)
        if node_match:
            result["node_id"] = node_match.group(1).replace("-", ":")

        return result

    @staticmethod
    def build_mcp_call(action: str, **kwargs) -> dict:
        """
        Build the MCP tool call payload for Figma operations.

        Actions: get_metadata, get_screenshot, get_design_context
        """
        tool_map = {
            "get_metadata": "mcp__claude_ai_Figma__get_metadata",
            "get_screenshot": "mcp__claude_ai_Figma__get_screenshot",
            "get_design_context": "mcp__claude_ai_Figma__get_design_context",
            "get_figjam": "mcp__claude_ai_Figma__get_figjam",
            "whoami": "mcp__claude_ai_Figma__whoami",
        }

        if action not in tool_map:
            raise ValueError(f"Unknown Figma action: {action}. Valid: {list(tool_map.keys())}")

        return {
            "tool": tool_map[action],
            "params": kwargs,
        }


figma_bridge = FigmaBridge()


# ═══════════════════════════════════════════════════════════════════
# Section 2: Reference DB
# ═══════════════════════════════════════════════════════════════════

def load_references() -> list[dict]:
    """Load curated design references from references.json."""
    if not REFERENCES_PATH.exists():
        log.warning("references.json not found at %s", REFERENCES_PATH)
        return []
    with open(REFERENCES_PATH, "r") as f:
        data = json.load(f)
    return data.get("references", [])


def search_references(query: str, industry: Optional[str] = None) -> list[dict]:
    """
    Search references by keyword or industry tag.
    Simple text matching — Phase 2 will add embedding-based search.
    """
    refs = load_references()
    query_lower = query.lower()
    results = []

    for ref in refs:
        # Match against name, principles, tags
        searchable = " ".join([
            ref.get("company", ""),
            " ".join(ref.get("principles", [])),
            " ".join(ref.get("tags", [])),
            ref.get("industry", ""),
            ref.get("description", ""),
        ]).lower()

        if query_lower in searchable:
            results.append(ref)
        elif industry and ref.get("industry", "").lower() == industry.lower():
            results.append(ref)

    return results


# ═══════════════════════════════════════════════════════════════════
# Section 3: Brief Parser
# ═══════════════════════════════════════════════════════════════════

# Keywords for classification
INDUSTRY_KEYWORDS = {
    "fintech": ["finance", "fintech", "banking", "payments", "trading", "investment", "wallet"],
    "saas": ["saas", "dashboard", "admin", "platform", "tool", "workspace", "productivity"],
    "ecommerce": ["shop", "store", "ecommerce", "e-commerce", "retail", "marketplace", "cart"],
    "healthcare": ["health", "medical", "clinic", "patient", "wellness", "telehealth"],
    "education": ["education", "learning", "course", "student", "school", "teach"],
    "social": ["social", "community", "chat", "messaging", "network", "feed"],
    "media": ["media", "content", "blog", "news", "publication", "editorial"],
    "developer": ["developer", "api", "dev tool", "cli", "sdk", "documentation", "docs"],
    "ai": ["ai", "machine learning", "ml", "model", "intelligence", "assistant", "agent"],
    "creative": ["creative", "design studio", "art", "portfolio", "studio", "agency"],
}

TONE_KEYWORDS = {
    "minimal": ["clean", "minimal", "simple", "sparse", "understated", "quiet"],
    "bold": ["bold", "striking", "dramatic", "loud", "impactful", "strong"],
    "warm": ["warm", "friendly", "approachable", "human", "soft", "gentle"],
    "professional": ["professional", "corporate", "enterprise", "formal", "business"],
    "playful": ["playful", "fun", "quirky", "colorful", "whimsical", "energetic"],
    "luxurious": ["luxury", "premium", "elegant", "refined", "sophisticated", "high-end"],
    "technical": ["technical", "precise", "data-driven", "analytical", "complex"],
}

AUDIENCE_KEYWORDS = {
    "founders": ["founder", "startup", "entrepreneur", "ceo", "solo"],
    "developers": ["developer", "engineer", "dev", "programmer", "technical"],
    "designers": ["designer", "creative", "artist", "ux", "ui"],
    "enterprise": ["enterprise", "corporate", "team", "organization", "company"],
    "consumers": ["consumer", "user", "people", "everyone", "general"],
    "prosumers": ["power user", "prosumer", "advanced", "expert"],
}


def _classify(text: str, keyword_map: dict) -> list[str]:
    """Match text against a keyword map, return matching categories."""
    text_lower = text.lower()
    matches = []
    for category, keywords in keyword_map.items():
        for kw in keywords:
            if kw in text_lower:
                matches.append(category)
                break
    return matches


def _extract_constraints(text: str) -> list[str]:
    """Extract explicit constraints from brief text."""
    constraints = []
    text_lower = text.lower()

    # Platform constraints
    if any(w in text_lower for w in ["mobile", "ios", "android", "responsive"]):
        constraints.append("mobile-first" if "mobile" in text_lower else "responsive")
    if any(w in text_lower for w in ["desktop", "web app"]):
        constraints.append("desktop")
    if "native" in text_lower:
        constraints.append("native")

    # Accessibility
    if any(w in text_lower for w in ["accessible", "accessibility", "a11y", "wcag"]):
        constraints.append("accessibility-required")

    # Dark mode
    if any(w in text_lower for w in ["dark mode", "dark theme", "dark"]):
        constraints.append("dark-mode")

    # Speed / performance
    if any(w in text_lower for w in ["fast", "lightweight", "performance", "speed"]):
        constraints.append("performance-critical")

    # Internationalization
    if any(w in text_lower for w in ["i18n", "multilingual", "international", "localization"]):
        constraints.append("i18n")

    return constraints


def parse_brief(text: str) -> dict:
    """
    Parse a natural language design brief into a structured format.

    Input: "A clean SaaS dashboard for fintech founders with dark mode"
    Output: {
        "raw": "A clean SaaS dashboard for fintech founders with dark mode",
        "industry": ["fintech", "saas"],
        "audience": ["founders"],
        "tone": ["minimal"],
        "constraints": ["dark-mode"],
        "matched_references": [...],
        "parsed_at": "2026-03-26T..."
    }
    """
    industries = _classify(text, INDUSTRY_KEYWORDS)
    tones = _classify(text, TONE_KEYWORDS)
    audiences = _classify(text, AUDIENCE_KEYWORDS)
    constraints = _extract_constraints(text)

    # Default fallbacks
    if not industries:
        industries = ["general"]
    if not tones:
        tones = ["minimal"]  # Genesis default aesthetic
    if not audiences:
        audiences = ["general"]

    # Find matching references
    matched_refs = []
    for ind in industries:
        matched_refs.extend(search_references(ind))
    # Deduplicate by company name
    seen = set()
    unique_refs = []
    for ref in matched_refs:
        company = ref.get("company", "")
        if company not in seen:
            seen.add(company)
            unique_refs.append(company)

    structured = {
        "raw": text,
        "industry": industries,
        "audience": audiences,
        "tone": tones,
        "constraints": constraints,
        "matched_references": unique_refs,
        "parsed_at": datetime.now(timezone.utc).isoformat(),
    }

    # Save to briefs directory
    brief_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    brief_path = BRIEFS_DIR / f"brief_{brief_id}.json"
    with open(brief_path, "w") as f:
        json.dump(structured, f, indent=2)
    log.info("Brief parsed and saved to %s", brief_path)

    return structured


# ═══════════════════════════════════════════════════════════════════
# CLI Interface
# ═══════════════════════════════════════════════════════════════════

def main():
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python3 core/design_module.py brief \"<natural language brief>\"")
        print("  python3 core/design_module.py references")
        print("  python3 core/design_module.py figma-test <file_key>")
        sys.exit(1)

    cmd = sys.argv[1]

    if cmd == "brief":
        if len(sys.argv) < 3:
            print("Error: provide a brief text")
            sys.exit(1)
        text = " ".join(sys.argv[2:])
        result = parse_brief(text)
        print(json.dumps(result, indent=2))

    elif cmd == "references":
        refs = load_references()
        if not refs:
            print("No references loaded. Check ~/AI/design/references.json")
            sys.exit(1)
        for ref in refs:
            print(f"  [{ref.get('company')}] {ref.get('description', '')}")
            for p in ref.get("principles", []):
                print(f"    • {p}")
            print()

    elif cmd == "figma-test":
        file_key = sys.argv[2] if len(sys.argv) > 2 else None
        if file_key:
            call = figma_bridge.build_mcp_call("get_metadata", fileKey=file_key)
            print("MCP call payload (use in Claude Code context):")
            print(json.dumps(call, indent=2))
        else:
            # Test URL parsing
            test_urls = [
                "https://www.figma.com/design/ABC123/MyDesign?node-id=1-2",
                "https://www.figma.com/design/XYZ/branch/BR1/MyFile",
                "https://www.figma.com/board/FJM1/MyBoard",
                "https://www.figma.com/make/MK1/MyMake",
            ]
            print("URL parsing tests:")
            for url in test_urls:
                parsed = figma_bridge.parse_figma_url(url)
                print(f"  {url}")
                print(f"    → {parsed}")
                print()

    else:
        print(f"Unknown command: {cmd}")
        sys.exit(1)


if __name__ == "__main__":
    main()
