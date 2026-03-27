#!/usr/bin/env python3
"""
Append a task to the chat_dispatch.json queue.
Used by Genesis Chat to safely add tasks without overwriting existing ones.

Usage:
    python3 ~/AI/tools/chat_dispatch_append.py '{"task_id":"chat_20260325_099","description":"do something","expected_output":"result","status":"pending"}'

Or from Python:
    from tools.chat_dispatch_append import append_task
    append_task({"task_id": "chat_...", "description": "...", "expected_output": "...", "status": "pending"})
"""

import json
import sys
import fcntl
from pathlib import Path
from datetime import datetime, timezone

DISPATCH_PATH = Path.home() / "AI" / "state" / "chat_dispatch.json"
LOCK_PATH = DISPATCH_PATH.with_suffix(".lock")


def append_task(task: dict) -> bool:
    """Append a task to the dispatch queue with file locking for safety."""
    # Ensure required fields
    if "status" not in task:
        task["status"] = "pending"
    if "created" not in task:
        task["created"] = datetime.now(timezone.utc).isoformat()

    DISPATCH_PATH.parent.mkdir(parents=True, exist_ok=True)

    # Use file locking to prevent race conditions
    with open(LOCK_PATH, "w") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        try:
            # Read existing queue
            if DISPATCH_PATH.exists():
                try:
                    raw = json.loads(DISPATCH_PATH.read_text())
                    if isinstance(raw, dict):
                        queue = [raw]  # Migrate legacy single-object
                    elif isinstance(raw, list):
                        queue = raw
                    else:
                        queue = []
                except json.JSONDecodeError:
                    queue = []
            else:
                queue = []

            # Check for duplicate task_id
            tid = task.get("task_id", "")
            if tid and any(t.get("task_id") == tid for t in queue):
                print(f"Task {tid} already exists in queue, skipping")
                return False

            # Append
            queue.append(task)

            # Atomic write
            tmp = DISPATCH_PATH.with_suffix(".tmp")
            tmp.write_text(json.dumps(queue, indent=2))
            tmp.rename(DISPATCH_PATH)

            print(f"Task {tid} appended to queue (queue size: {len(queue)})")
            return True
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: chat_dispatch_append.py '<json task>'")
        sys.exit(1)
    try:
        task = json.loads(sys.argv[1])
        success = append_task(task)
        sys.exit(0 if success else 1)
    except json.JSONDecodeError as e:
        print(f"Invalid JSON: {e}")
        sys.exit(1)
