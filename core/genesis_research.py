"""
Genesis Research Engine — McKinsey-level structured research via worker dispatch.

Not a monolith engine. Structured prompt templates that enforce methodology.
Workers do the heavy lifting. Genesis orchestrates, cross-references, synthesizes.

Design:
- Hypothesis-driven (McKinsey 7-step)
- MECE decomposition
- Multi-source verification with confidence scoring
- Pyramid Principle output
- Events emitted at every stage

Usage:
    from core.genesis_research import run_research

    result = await run_research("Korean small business AI adoption 2026", depth="standard")
    # → report saved to ~/AI/research/reports/{id}.md + {id}.json
"""

import asyncio
import json
import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

logger = logging.getLogger("genesis.research")

ROOT = Path.home() / "AI"
REPORTS_DIR = ROOT / "research" / "reports"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

# Try to import events for Learn integration
try:
    from core.genesis_events import events as _events
except ImportError:
    _events = None


def _gen_research_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


# ── Stage 1: Problem Definition ──

def define_problem(question: str, depth: str = "standard") -> dict:
    """Structure the research question. No worker needed — Genesis does this."""
    time_budgets = {"surface": 600, "standard": 1800, "deep": 7200}
    source_counts = {"surface": 3, "standard": 8, "deep": 20}

    return {
        "question": question,
        "depth": depth,
        "time_budget_seconds": time_budgets.get(depth, 1800),
        "target_sources": source_counts.get(depth, 8),
    }


# ── Stage 2: Hypothesis Generation Prompt ──

HYPOTHESIS_PROMPT = """You are a McKinsey-trained research analyst. Given a research question, generate structured hypotheses.

Research question: {question}
Depth: {depth}

Your task:
1. Form 2-3 hypotheses that could answer this question. These are educated guesses BEFORE gathering data.
2. For each hypothesis, identify what data would prove or disprove it.
3. Structure as a MECE (Mutually Exclusive, Collectively Exhaustive) issue tree.

Output ONLY valid JSON (no markdown, no explanation):
{{
    "primary_hypothesis": "your best guess at the answer",
    "alternative_hypotheses": ["alternative 1", "alternative 2"],
    "issue_tree": {{
        "branch_1": {{"question": "sub-question 1", "data_needed": "what data proves/disproves this"}},
        "branch_2": {{"question": "sub-question 2", "data_needed": "what data proves/disproves this"}},
        "branch_3": {{"question": "sub-question 3", "data_needed": "what data proves/disproves this"}}
    }},
    "quick_wins": ["fastest data point to check first", "second fastest"]
}}"""


# ── Stage 3: Data Gathering Prompt ──

GATHERING_PROMPT = """You are a research analyst gathering data to test a specific hypothesis.

Research question: {question}
Hypothesis to test: {hypothesis}
Data needed: {data_needed}
Source tier guidance:
- Tier 1 (highest): Expert interviews, primary data, proprietary datasets
- Tier 2 (premium): Industry reports (Gartner, Forrester), SEC filings, financial data
- Tier 3 (public): Government data, academic papers, company websites, verified news
- Tier 4 (unverified): Blog posts, social media, general web results

Search the web thoroughly. For EACH finding:
1. Record the exact source URL
2. Assign a source tier (1-4)
3. Rate your confidence (0.0-1.0)
4. Note which hypothesis this supports or contradicts

Output ONLY valid JSON (no markdown, no explanation):
{{
    "hypothesis_tested": "{hypothesis}",
    "findings": [
        {{
            "finding": "specific fact or data point",
            "source": "URL or reference",
            "source_tier": 3,
            "confidence": 0.7,
            "supports_hypothesis": true,
            "reasoning": "why this supports/contradicts the hypothesis"
        }}
    ],
    "gaps": ["things you searched for but couldn't find"],
    "sources_consulted": 5
}}"""


# ── Stage 5: Synthesis Prompt ──

SYNTHESIS_PROMPT = """You are a senior consultant synthesizing research findings into an executive report.

Research question: {question}
Hypotheses tested: {hypotheses}
All findings (from multiple sources): {findings_json}

Apply the Pyramid Principle:
1. Start with the answer (executive summary — 3 sentences max)
2. Support with key findings (each with confidence score and evidence)
3. State which hypotheses were confirmed/disproven
4. List what you still don't know (explicit unknowns)
5. Give actionable recommendations

Output ONLY valid JSON (no markdown, no explanation):
{{
    "executive_summary": "3 sentences. Answer first, then context.",
    "key_findings": [
        {{
            "finding": "...",
            "confidence": 0.85,
            "evidence": ["source1 URL", "source2 URL"],
            "impact": "high"
        }}
    ],
    "hypothesis_results": {{
        "H1": {{"status": "confirmed", "evidence_count": 3}},
        "H2": {{"status": "disproven", "evidence_count": 2}}
    }},
    "unknowns": ["things we couldn't determine"],
    "recommendations": [
        {{
            "action": "specific action to take",
            "rationale": "why",
            "confidence": 0.8,
            "priority": "high"
        }}
    ],
    "quality_score": 0.75,
    "research_metadata": {{
        "sources_consulted": 12,
        "findings_count": 24,
        "verified_count": 18,
        "depth": "standard"
    }}
}}"""


async def _run_worker(prompt: str, timeout: int = 300) -> str:
    """Run a Claude CLI worker and return stdout."""
    claude_path = shutil.which("claude")
    if not claude_path:
        raise RuntimeError("claude not found in PATH")

    proc = await asyncio.create_subprocess_exec(
        claude_path, "-p", prompt,
        "--model", "sonnet",
        "--output-format", "text",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=str(ROOT),
    )

    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        proc.kill()
        raise RuntimeError(f"Worker timed out after {timeout}s")

    return stdout.decode(errors="replace").strip()


def _parse_json_response(text: str) -> dict:
    """Extract JSON from worker response, handling markdown fences."""
    # Strip markdown code fences if present
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.split("\n")
        # Remove first and last lines (fences)
        lines = [l for l in lines if not l.strip().startswith("```")]
        cleaned = "\n".join(lines).strip()

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        # Try to find JSON object in the text
        start = cleaned.find("{")
        end = cleaned.rfind("}") + 1
        if start >= 0 and end > start:
            try:
                return json.loads(cleaned[start:end])
            except json.JSONDecodeError:
                pass
    return {"error": "Failed to parse JSON", "raw": text[:500]}


def _cross_reference(all_findings: list[dict]) -> list[dict]:
    """Cross-reference findings across sources. Boost confidence for multi-source claims."""
    # Group similar findings
    verified = []
    for f in all_findings:
        finding_text = f.get("finding", "").lower()[:100]
        # Check if similar finding exists from another source
        similar_count = sum(
            1 for other in all_findings
            if other is not f
            and _text_similarity(finding_text, other.get("finding", "").lower()[:100]) > 0.5
        )
        f["cross_referenced"] = similar_count > 0
        f["multi_source_count"] = similar_count + 1
        # Boost confidence for multi-source findings
        if similar_count > 0:
            original_conf = f.get("confidence", 0.5)
            f["confidence"] = min(1.0, original_conf + 0.15 * similar_count)
        verified.append(f)
    return verified


def _text_similarity(a: str, b: str) -> float:
    """Simple word overlap similarity."""
    words_a = set(a.split())
    words_b = set(b.split())
    if not words_a or not words_b:
        return 0.0
    intersection = words_a & words_b
    return len(intersection) / max(len(words_a), len(words_b))


def _format_markdown_report(research_id: str, question: str, problem: dict,
                            hypotheses: dict, findings: list, synthesis: dict) -> str:
    """Format research results as a readable markdown report."""
    report = []
    report.append(f"# Research Report: {question}")
    report.append(f"**ID:** {research_id}")
    report.append(f"**Date:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    report.append(f"**Depth:** {problem.get('depth', 'standard')}")
    report.append("")

    # Executive summary
    exec_summary = synthesis.get("executive_summary", "No summary available.")
    report.append(f"## Executive Summary\n\n{exec_summary}")
    report.append("")

    # Hypotheses
    report.append("## Hypotheses Tested")
    report.append(f"\n**Primary:** {hypotheses.get('primary_hypothesis', 'N/A')}")
    for i, alt in enumerate(hypotheses.get("alternative_hypotheses", []), 1):
        report.append(f"**Alternative {i}:** {alt}")
    report.append("")

    # Hypothesis results
    h_results = synthesis.get("hypothesis_results", {})
    if h_results:
        report.append("## Hypothesis Results")
        for h, result in h_results.items():
            status = result.get("status", "unknown")
            evidence = result.get("evidence_count", 0)
            report.append(f"- **{h}**: {status} ({evidence} evidence points)")
        report.append("")

    # Key findings
    key_findings = synthesis.get("key_findings", [])
    if key_findings:
        report.append("## Key Findings")
        for kf in key_findings:
            conf = kf.get("confidence", 0)
            impact = kf.get("impact", "medium")
            report.append(f"\n### [{impact.upper()}] Confidence: {conf:.0%}")
            report.append(kf.get("finding", ""))
            evidence = kf.get("evidence", [])
            if evidence:
                report.append("Sources: " + ", ".join(evidence[:3]))
        report.append("")

    # Unknowns
    unknowns = synthesis.get("unknowns", [])
    if unknowns:
        report.append("## What We Don't Know")
        for u in unknowns:
            report.append(f"- {u}")
        report.append("")

    # Recommendations
    recs = synthesis.get("recommendations", [])
    if recs:
        report.append("## Recommendations")
        for r in recs:
            priority = r.get("priority", "medium")
            conf = r.get("confidence", 0)
            report.append(f"\n### [{priority.upper()}] Confidence: {conf:.0%}")
            report.append(f"**Action:** {r.get('action', '')}")
            report.append(f"**Rationale:** {r.get('rationale', '')}")
        report.append("")

    # Metadata
    meta = synthesis.get("research_metadata", {})
    quality = synthesis.get("quality_score", 0)
    report.append("## Research Metadata")
    report.append(f"- Sources consulted: {meta.get('sources_consulted', 'N/A')}")
    report.append(f"- Total findings: {meta.get('findings_count', len(findings))}")
    report.append(f"- Verified findings: {meta.get('verified_count', 'N/A')}")
    report.append(f"- Quality score: {quality:.0%}")

    return "\n".join(report)


async def run_research(question: str, depth: str = "standard") -> dict:
    """
    Run full McKinsey-methodology research pipeline.
    Returns report dict and saves to ~/AI/research/reports/.
    """
    research_id = _gen_research_id()
    logger.info(f"[research] Starting: {question[:80]} (depth={depth}, id={research_id})")

    if _events:
        _events.emit("research.started", source="research", actor="genesis",
                     payload={"research_id": research_id, "question": question[:500], "depth": depth})

    # Stage 1: Problem definition
    problem = define_problem(question, depth)

    # Stage 2: Hypothesis generation
    logger.info(f"[research] Stage 2: Generating hypotheses")
    hyp_prompt = HYPOTHESIS_PROMPT.format(question=question, depth=depth)
    hyp_raw = await _run_worker(hyp_prompt, timeout=120)
    hypotheses = _parse_json_response(hyp_raw)

    if "error" in hypotheses:
        logger.warning(f"[research] Hypothesis generation failed: {hypotheses.get('error')}")
        hypotheses = {
            "primary_hypothesis": f"Primary drivers of: {question}",
            "alternative_hypotheses": [],
            "issue_tree": {"branch_1": {"question": question, "data_needed": "general data"}},
            "quick_wins": [],
        }

    # Stage 3: Data gathering (parallel workers per hypothesis branch)
    logger.info(f"[research] Stage 3: Gathering data ({len(hypotheses.get('issue_tree', {}))} branches)")
    all_findings = []
    gather_tasks = []

    branches = hypotheses.get("issue_tree", {})
    for branch_name, branch in branches.items():
        branch_q = branch.get("question", question)
        data_needed = branch.get("data_needed", "relevant data")
        hyp = hypotheses.get("primary_hypothesis", question)

        prompt = GATHERING_PROMPT.format(
            question=question, hypothesis=hyp, data_needed=data_needed
        )
        per_branch_timeout = max(180, problem["time_budget_seconds"] // max(len(branches), 1))
        gather_tasks.append(_run_worker(prompt, timeout=per_branch_timeout))

    # Run gathering in parallel
    gather_results = await asyncio.gather(*gather_tasks, return_exceptions=True)

    for result in gather_results:
        if isinstance(result, Exception):
            logger.warning(f"[research] Gathering worker failed: {result}")
            continue
        parsed = _parse_json_response(result)
        findings = parsed.get("findings", [])
        for f in findings:
            if _events:
                _events.emit("research.finding", source="research", actor="worker",
                             payload={"research_id": research_id,
                                      "finding": f.get("finding", "")[:200],
                                      "source_tier": f.get("source_tier"),
                                      "confidence": f.get("confidence")})
        all_findings.extend(findings)

    logger.info(f"[research] Stage 3 complete: {len(all_findings)} findings from {len(gather_results)} workers")

    # Stage 4: Cross-reference
    logger.info(f"[research] Stage 4: Cross-referencing")
    verified_findings = _cross_reference(all_findings)

    # Stage 5: Synthesis
    logger.info(f"[research] Stage 5: Synthesizing")
    findings_json = json.dumps(verified_findings[:30], ensure_ascii=False, indent=2)  # Cap to prevent token overflow
    hyp_summary = json.dumps({
        "H1": hypotheses.get("primary_hypothesis", ""),
        **{f"H{i+2}": h for i, h in enumerate(hypotheses.get("alternative_hypotheses", []))},
    }, ensure_ascii=False)

    synth_prompt = SYNTHESIS_PROMPT.format(
        question=question, hypotheses=hyp_summary, findings_json=findings_json
    )
    synth_raw = await _run_worker(synth_prompt, timeout=180)
    synthesis = _parse_json_response(synth_raw)

    if "error" in synthesis:
        logger.warning(f"[research] Synthesis failed: {synthesis.get('error')}")
        synthesis = {
            "executive_summary": f"Research on '{question}' produced {len(all_findings)} findings but synthesis failed.",
            "key_findings": [{"finding": f.get("finding", ""), "confidence": f.get("confidence", 0.5)}
                             for f in verified_findings[:5]],
            "hypothesis_results": {},
            "unknowns": ["Synthesis failed — raw findings available"],
            "recommendations": [],
            "quality_score": 0.3,
            "research_metadata": {"sources_consulted": len(all_findings), "findings_count": len(all_findings)},
        }

    # Save reports
    report_json = {
        "research_id": research_id,
        "question": question,
        "depth": depth,
        "problem": problem,
        "hypotheses": hypotheses,
        "findings": verified_findings,
        "synthesis": synthesis,
        "created": datetime.now(timezone.utc).isoformat(),
    }

    json_path = REPORTS_DIR / f"{research_id}_report.json"
    json_path.write_text(json.dumps(report_json, ensure_ascii=False, indent=2))

    md_report = _format_markdown_report(research_id, question, problem, hypotheses, verified_findings, synthesis)
    md_path = REPORTS_DIR / f"{research_id}.md"
    md_path.write_text(md_report)

    if _events:
        _events.emit("research.completed", source="research", actor="genesis",
                     payload={
                         "research_id": research_id,
                         "question": question[:200],
                         "depth": depth,
                         "findings_count": len(all_findings),
                         "quality_score": synthesis.get("quality_score", 0),
                         "report_path": str(md_path),
                     })

    logger.info(f"[research] Complete: {research_id} — {len(all_findings)} findings, "
                f"quality={synthesis.get('quality_score', 0):.0%}")

    return {
        "ok": True,
        "research_id": research_id,
        "report_path": str(md_path),
        "json_path": str(json_path),
        "findings_count": len(all_findings),
        "quality_score": synthesis.get("quality_score", 0),
        "executive_summary": synthesis.get("executive_summary", ""),
    }
