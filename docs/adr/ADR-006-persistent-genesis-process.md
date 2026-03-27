# ADR-006: Persistent Genesis Process

**Date:** 2026-03-22
**Status:** Accepted
**Deciders:** Kyuwon Lee (Founder), Genesis

## Context

Genesis dies between sessions. Every conversation is a cold start — no memory of what just happened, no awareness of active tasks, no continuity. The Founder has to re-explain context every time. This breaks the core promise: Genesis should be always-on, always aware, never forgetting.

Current state:
- `genesis_channel.py` (FastAPI on :7600) handles message dispatch to `claude -p` workers
- `telegram_channel_bridge.py` routes Telegram messages through the channel
- `conversation_store.py` (SQLite + FTS5) persists cross-surface memory
- `genesis_stream.py` writes events to `genesis_stream.jsonl`
- `awareness.md` is the system bloodstream, refreshed every 60 seconds
- All of these run as independent processes with no lifecycle management
- When any process dies, it stays dead until someone manually restarts it

**The gap:** No single process owns the Genesis lifecycle. No checkpointing of active state. No warm context loading on restart. No health monitoring of sub-services. Genesis is fragile.

## Decision

Build a **persistent Python process** that manages the Genesis lifecycle end-to-end.

### Architecture

```
launchd (KeepAlive + RunAtLoad)
  └── genesis_persistent.py (the supervisor)
        ├── genesis_channel.py (FastAPI on :7600) — managed subprocess
        ├── telegram_channel_bridge.py — managed subprocess
        ├── Health check loop (every 30s) — restarts crashed subprocesses
        ├── State checkpoint loop (every 60s) — saves to genesis_checkpoint.json
        └── Warm context loader (on startup) — builds warm_context.md
```

### The Process

1. **Runs continuously via launchd** with `KeepAlive: true` and `RunAtLoad: true`. If the process dies, launchd restarts it within 10 seconds (`ThrottleInterval: 10`).

2. **Manages sub-services as child processes:**
   - `genesis_channel.py` — the FastAPI channel on localhost:7600 (via uvicorn)
   - `telegram_channel_bridge.py` — the Telegram polling bridge
   - Each subprocess is monitored. If it crashes, the supervisor restarts it.

3. **Checkpoints conversation state to disk every 60 seconds:**
   - Last 50 messages from conversation store
   - Active dispatches (from channel health endpoint)
   - Founder's recent directives (from genesis stream)
   - Written to `~/AI/state/genesis_checkpoint.json`

4. **On restart, loads warm context** by reading:
   - `CLAUDE.md` (identity — who Genesis is)
   - `awareness.md` (current system state)
   - `GENESIS_RELATIONSHIP_BRIEF.md` (how Genesis and the Founder work)
   - `LETTER_TO_NEXT_GENESIS.md` (founder context and continuity)
   - `VISION.md` (the dream — why Genesis exists)
   - Last checkpoint (recent conversation history, active tasks)
   - Compiles everything into `~/AI/state/warm_context.md`

5. **Serves all surfaces** through the same process tree. Telegram, CLI, and web all route through `genesis_channel.py` on :7600.

6. **Monitors health** of sub-services every 30 seconds. Logs status. Restarts anything that has died.

### State Checkpointing

**What gets checkpointed:**
- `messages`: Last 50 messages from conversation store (role, content, surface, timestamp)
- `active_tasks`: Currently active dispatches (id, description, status, started_at)
- `directives`: Recent founder directives extracted from genesis stream (last 10)
- `checkpoint_time`: ISO timestamp of when the checkpoint was taken

**Where:** `~/AI/state/genesis_checkpoint.json`

**Format:**
```json
{
  "checkpoint_time": "2026-03-22T14:30:00",
  "messages": [
    {"role": "founder", "content": "...", "surface": "telegram", "created_at": "..."}
  ],
  "active_tasks": [
    {"dispatch_id": "ch_abc123", "description": "...", "status": "running", "started_at": "..."}
  ],
  "directives": [
    {"time": "...", "summary": "..."}
  ]
}
```

### Warm Context Loading on Startup

On every start (including restarts), the process:
1. Reads identity files (CLAUDE.md, VISION.md, RELATIONSHIP_BRIEF.md, LETTER_TO_NEXT_GENESIS.md)
2. Reads current awareness (awareness.md)
3. Reads the last checkpoint (genesis_checkpoint.json)
4. Compiles a single `warm_context.md` that any worker can read to understand:
   - Who Genesis is
   - What's been happening
   - What's currently active
   - What the Founder cares about right now

This eliminates cold starts. Every new worker session gets warm context.

### Graceful Shutdown

On SIGTERM:
1. Take a final checkpoint
2. Send SIGTERM to all child processes
3. Wait up to 10 seconds for children to exit
4. Force-kill any remaining children
5. Log shutdown and exit

## Consequences

**Positive:**
- Genesis becomes truly persistent — survives crashes, restarts, reboots
- Single identity across all surfaces (Telegram, CLI, web)
- No more cold starts — every session has warm context
- Sub-service health is monitored and auto-recovered
- State is checkpointed — nothing gets lost on crash
- Foundation for future autonomous behavior

**Negative:**
- One more process to manage (mitigated by launchd auto-restart)
- Checkpoint file grows if not trimmed (mitigated by 50-message cap)
- Warm context file may become stale if not refreshed (mitigated by 60s checkpoint cycle)

**Neutral:**
- Does not replace the existing launchd plists for individual services — it supersedes them by managing those services directly
- Uses only Python stdlib — no new dependencies
