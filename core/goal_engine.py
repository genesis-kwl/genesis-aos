#!/usr/bin/env python3
"""
Goal Engine — Decomposes high-level goals into dispatchable tasks.

Founder says "build X". Genesis breaks it into tasks, identifies
dependencies, dispatches independent tasks in parallel.

Usage:
    POST /api/goal {"goal": "...", "context": "..."}
    Returns: {goal_id, tasks: [{task_id, description, depends_on, status}]}
"""

import asyncio
import json
import logging
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path.home() / "AI"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "core"))

log = logging.getLogger("genesis.goal_engine")

DECOMPOSITION_PROMPT = """You are Genesis AI's planning engine. The Founder gave a goal. Break it into concrete tasks.

GOAL: {goal}
{context_block}

Rules:
- Each task must be completable by a single worker in under 5 minutes
- Each task must have a clear, verifiable output
- Identify dependencies between tasks (which tasks must finish before others can start)
- Independent tasks will run in parallel
- Be specific — "write the code" is bad, "create ~/AI/core/foo.py with class Foo that does X" is good

Return ONLY valid JSON:
{{
  "tasks": [
    {{
      "id": 1,
      "description": "What to do",
      "expected_output": "What the result should be",
      "depends_on": [],
      "estimated_seconds": 60
    }}
  ],
  "reasoning": "One sentence on why you decomposed it this way"
}}"""


async def decompose_goal(goal: str, context: str = "") -> dict:
    """Use claude -p to decompose a goal into tasks."""
    context_block = f"\nCONTEXT: {context}" if context else ""
    prompt = DECOMPOSITION_PROMPT.format(goal=goal, context_block=context_block)

    claude_path = shutil.which("claude")
    if not claude_path:
        return {"error": "claude not found in PATH"}

    try:
        proc = await asyncio.create_subprocess_exec(
            claude_path, "-p", prompt,
            "--output-format", "json",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(ROOT),
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=60)
        output = stdout.decode().strip()

        # Parse the JSON response
        try:
            result = json.loads(output)
            # If claude returned a wrapper, extract the actual content
            if "result" in result:
                text = result["result"]
            else:
                text = output
        except json.JSONDecodeError:
            text = output

        # Extract JSON from the text
        if isinstance(text, str):
            if "```json" in text:
                text = text.split("```json")[1].split("```")[0]
            elif "```" in text:
                text = text.split("```")[1].split("```")[0]
            try:
                return json.loads(text.strip())
            except json.JSONDecodeError:
                return {"error": f"Failed to parse decomposition", "raw": text[:500]}

        return text if isinstance(text, dict) else {"error": "Unexpected format", "raw": str(text)[:500]}

    except asyncio.TimeoutError:
        return {"error": "Decomposition timed out (60s)"}
    except Exception as e:
        return {"error": str(e)}


async def execute_goal(goal: str, context: str = "", dispatch_fn=None) -> dict:
    """Decompose a goal and dispatch all independent tasks in parallel."""
    # Step 1: Decompose
    decomposition = await decompose_goal(goal, context)
    if "error" in decomposition:
        return decomposition

    tasks = decomposition.get("tasks", [])
    if not tasks:
        return {"error": "No tasks generated", "decomposition": decomposition}

    # Step 2: Build dependency graph
    goal_id = f"g_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
    task_map = {}  # id -> task
    dispatched = []
    queued = []

    for t in tasks:
        tid = t.get("id", 0)
        deps = t.get("depends_on", [])
        task_map[tid] = {
            "goal_id": goal_id,
            "local_id": tid,
            "description": t.get("description", ""),
            "expected_output": t.get("expected_output", ""),
            "depends_on": deps,
            "status": "queued",
            "dispatch_task_id": None,
        }

    # Step 3: Dispatch independent tasks (no dependencies)
    if dispatch_fn:
        for tid, task in task_map.items():
            if not task["depends_on"]:
                result = dispatch_fn(task["description"], task["expected_output"])
                task["status"] = "dispatched"
                task["dispatch_task_id"] = result.get("task_id") if result else None
                dispatched.append(tid)
            else:
                queued.append(tid)

    return {
        "goal_id": goal_id,
        "goal": goal,
        "reasoning": decomposition.get("reasoning", ""),
        "total_tasks": len(tasks),
        "dispatched": len(dispatched),
        "queued": len(queued),
        "tasks": list(task_map.values()),
    }
