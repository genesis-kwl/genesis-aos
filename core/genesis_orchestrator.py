"""
Genesis Orchestrator — Pure Python task decomposition and coordination.
No model calls. Deterministic. $0/month.

Handles:
1. Task decomposition (big task → small tasks)
2. Dependency detection (sequential vs parallel)
3. Retry on timeout
4. Result aggregation (all done → combined report)
"""

import re
import json
import logging
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger("genesis.orchestrator")


# ══════════════════════════════════════════════
#  1. TASK DECOMPOSITION — split big tasks into small ones
# ══════════════════════════════════════════════

def decompose(description: str, expected_output: str = "") -> list[dict]:
    """
    Split one big build description into independent sub-tasks.
    Pure regex. No model. Returns list of {desc, expected, sequential}.
    
    Rules:
    1. Multiple [BUILD:] tags → each is a task
    2. Numbered items (1. 2. 3. or 1) 2) 3)) → each is a task
    3. Semicolons or Korean conjunctions → split
    4. If still one big chunk >300 chars → flag as too_large
    """
    tasks = []
    
    # ── Rule 1: Multiple [BUILD:] tags ──
    build_matches = re.findall(
        r'\[BUILD:\s*(.*?)\s*\|\s*expected:\s*(.*?)\s*\]',
        description, re.IGNORECASE | re.DOTALL
    )
    if len(build_matches) > 1:
        for desc, exp in build_matches:
            tasks.append({
                "desc": desc.strip(),
                "expected": exp.strip(),
                "sequential": False,
            })
        logger.info(f"[orchestrator] Decomposed via BUILD tags: {len(tasks)} tasks")
        return tasks
    
    # ── Rule 2: Numbered items ──
    # Match patterns like "1. ", "1) ", "2. ", "2) " at line start
    numbered_pattern = r'(?:^|\n)\s*(\d+)[.\)]\s+(.+?)(?=(?:\n\s*\d+[.\)]\s)|\Z)'
    numbered_matches = re.findall(numbered_pattern, description, re.DOTALL)
    if len(numbered_matches) >= 2:
        for num, content in numbered_matches:
            content = content.strip()
            if len(content) > 10:  # Skip tiny fragments
                # Detect dependency keywords
                seq = _has_dependency(content)
                tasks.append({
                    "desc": content,
                    "expected": "",
                    "sequential": seq,
                })
        if tasks:
            logger.info(f"[orchestrator] Decomposed via numbered items: {len(tasks)} tasks")
            return tasks
    
    # ── Rule 3: Delimiter split (semicolons, Korean conjunctions) ──
    delimiters = r';\s*|。\s*'
    parts = re.split(delimiters, description)
    parts = [p.strip() for p in parts if len(p.strip()) > 15]
    if len(parts) >= 2:
        for p in parts:
            tasks.append({
                "desc": p,
                "expected": "",
                "sequential": _has_dependency(p),
            })
        logger.info(f"[orchestrator] Decomposed via delimiters: {len(tasks)} tasks")
        return tasks
    
    # ── Rule 4: Single task — check if too large ──
    too_large = len(description) > 300
    tasks.append({
        "desc": description,
        "expected": expected_output,
        "sequential": False,
        "too_large": too_large,
    })
    if too_large:
        logger.warning(f"[orchestrator] Task too large ({len(description)} chars) but could not decompose")
    
    return tasks


# ══════════════════════════════════════════════
#  2. DEPENDENCY DETECTION — which tasks need ordering
# ══════════════════════════════════════════════

_DEPENDENCY_KEYWORDS = [
    "후에", "다음에", "완료 후", "끝나면", "after", "then",
    "depends on", "requires", "먼저", "first",
    "재시작", "restart",  # restart depends on prior changes
]

def _has_dependency(text: str) -> bool:
    """Check if a task description implies it depends on a prior task."""
    text_lower = text.lower()
    return any(kw in text_lower for kw in _DEPENDENCY_KEYWORDS)


def order_tasks(tasks: list[dict]) -> list[list[dict]]:
    """
    Order tasks into execution waves.
    Wave 0: all parallel (independent) tasks
    Wave 1: first sequential task (depends on wave 0)
    Wave 2: second sequential task (depends on wave 1)
    ...
    
    Returns list of waves. Each wave is a list of tasks that can run in parallel.
    """
    parallel = [t for t in tasks if not t.get("sequential", False)]
    sequential = [t for t in tasks if t.get("sequential", False)]
    
    waves = []
    if parallel:
        waves.append(parallel)
    for t in sequential:
        waves.append([t])
    
    # If everything is parallel, one wave
    if not waves:
        waves.append(tasks)
    
    logger.info(f"[orchestrator] Ordered into {len(waves)} waves: "
                f"{[len(w) for w in waves]} tasks per wave")
    return waves


# ══════════════════════════════════════════════
#  3. RETRY LOGIC — handle timeouts intelligently
# ══════════════════════════════════════════════

MAX_RETRIES = 2
RETRY_TIMEOUT_MULTIPLIER = 1.5  # each retry gets 50% more time

def should_retry(task_result: dict, retry_count: int = 0) -> dict:
    """
    Decide if a failed task should be retried.
    Returns {retry: bool, new_timeout: int, reason: str}
    """
    status = task_result.get("status", "")
    
    if status == "timeout" and retry_count < MAX_RETRIES:
        original_timeout = task_result.get("timeout", 300)
        new_timeout = int(original_timeout * RETRY_TIMEOUT_MULTIPLIER)
        return {
            "retry": True,
            "new_timeout": min(new_timeout, 900),  # cap at 15 minutes
            "reason": f"Timeout retry {retry_count + 1}/{MAX_RETRIES}, timeout {original_timeout}→{new_timeout}s",
            "retry_count": retry_count + 1,
        }
    
    if status == "failed" and retry_count < 1:
        summary = task_result.get("summary", "").lower()
        # Only retry on transient failures, not logic errors
        transient_signals = ["connection", "network", "timeout", "temporary", "unavailable"]
        if any(s in summary for s in transient_signals):
            return {
                "retry": True,
                "new_timeout": task_result.get("timeout", 300),
                "reason": f"Transient failure retry: {summary[:80]}",
                "retry_count": retry_count + 1,
            }
    
    return {"retry": False, "reason": f"No retry: status={status}, retries={retry_count}"}


# ══════════════════════════════════════════════
#  4. RESULT AGGREGATION — combine results into report
# ══════════════════════════════════════════════

def aggregate_results(task_ids: list[str], results: dict) -> str:
    """
    Combine multiple task results into a single Telegram-friendly report.
    
    Args:
        task_ids: list of task IDs that were part of this orchestration
        results: dict of {task_id: result_dict}
    
    Returns: formatted report string
    """
    done = []
    failed = []
    pending = []
    
    for tid in task_ids:
        r = results.get(tid)
        if not r:
            pending.append(tid)
            continue
        status = r.get("status", "unknown")
        summary = r.get("summary", "요약 없음")[:100]
        if status == "done":
            done.append(f"✅ {tid}: {summary}")
        else:
            failed.append(f"❌ {tid} [{status}]: {summary}")
    
    lines = [f"📋 빌드 종합 보고 ({len(task_ids)}개 task)"]
    
    if done:
        lines.append(f"\n완료: {len(done)}개")
        lines.extend(done)
    
    if failed:
        lines.append(f"\n실패: {len(failed)}개")
        lines.extend(failed)
    
    if pending:
        lines.append(f"\n대기 중: {len(pending)}개")
        lines.extend([f"⏳ {tid}" for tid in pending])
    
    all_done = len(pending) == 0
    all_success = len(failed) == 0 and all_done
    
    if all_success:
        lines.append(f"\n🎉 전부 완료!")
    elif all_done:
        lines.append(f"\n⚠️ {len(failed)}개 실패. 확인 필요.")
    
    return "\n".join(lines)


# ══════════════════════════════════════════════
#  5. MULTI-BUILD INTENT EXTRACTION
# ══════════════════════════════════════════════

def extract_build_intents(reply: str) -> list[dict]:
    """
    Extract ALL [BUILD:] tags from a reply. Not just the first one.
    Returns list of {description, expected_output}.
    """
    pattern = r'\[BUILD:\s*(.*?)\s*\|\s*expected:\s*(.*?)\s*\]'
    matches = re.findall(pattern, reply, re.IGNORECASE | re.DOTALL)
    return [
        {"description": m[0].strip(), "expected_output": m[1].strip()}
        for m in matches
    ]


# ══════════════════════════════════════════════
#  6. ORCHESTRATE — the main entry point
# ══════════════════════════════════════════════

def orchestrate(description: str, expected_output: str = "") -> dict:
    """
    Main orchestration entry point.
    Takes a build description, returns execution plan.
    
    Returns:
    {
        "tasks": [{"desc": ..., "expected": ..., "sequential": bool}],
        "waves": [[task, task], [task]],  # parallel groups
        "total": int,
        "parallel_count": int,
        "sequential_count": int,
        "too_large_warning": bool,
    }
    """
    tasks = decompose(description, expected_output)
    waves = order_tasks(tasks)
    
    parallel_count = sum(1 for t in tasks if not t.get("sequential", False))
    sequential_count = sum(1 for t in tasks if t.get("sequential", False))
    too_large = any(t.get("too_large", False) for t in tasks)
    
    plan = {
        "tasks": tasks,
        "waves": waves,
        "total": len(tasks),
        "parallel_count": parallel_count,
        "sequential_count": sequential_count,
        "too_large_warning": too_large,
    }
    
    logger.info(f"[orchestrator] Plan: {len(tasks)} tasks, {len(waves)} waves, "
                f"{parallel_count} parallel, {sequential_count} sequential")
    
    return plan
