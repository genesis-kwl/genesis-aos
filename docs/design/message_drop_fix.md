# Message Drop Fix: Telegram Messages Lost During Tool Calls

**Date:** 2026-03-25
**Status:** Layer 1 + Layer 2 Implemented (BUG-1 t_20260325_056)
**Author:** Genesis (Worker t_20260325_007)
**Problem:** Founder sends Telegram messages while Genesis Chat is mid-tool-call; messages queue as system reminders but get buried or missed entirely.

---

## 1. Root Cause Analysis

### How the Pipeline Actually Works

```
Telegram Bot API
  → Grammy long-poll (server.ts)
    → gate() access check
      → MCP notification: notifications/claude/channel
        → Claude Code receives as <channel> XML tag in conversation context
          → Genesis Chat processes and responds via reply tool
```

**The critical bottleneck:** Claude Code is single-threaded per session. When Genesis Chat is executing a tool call (Write, Edit, memory save, dispatch write to chat_dispatch.json), the session cannot process new incoming MCP notifications until the current tool call completes and control returns to the model.

### What Happens to Messages Mid-Operation

1. **Telegram plugin receives the message** — this always works. The Grammy bot polls independently of Claude.
2. **Plugin sends MCP notification** — fire-and-forget, no ACK, no retry, no buffer.
3. **Claude Code receives the notification** — it arrives and gets queued as a `<system-reminder>` appended to the conversation context.
4. **But Claude can't act on it** — the model is waiting for the current tool call to return. It doesn't get a chance to "see" the new message until the tool finishes and the model generates its next response.
5. **If multiple messages arrive during one tool call** — they all pile up as system reminders. When the tool finishes, the model may address only the most recent one, or may miss earlier ones entirely because they're buried in context.

### Why This Is Structural

- **Not an attention problem:** Genesis isn't ignoring messages. It literally cannot process them mid-tool-call.
- **Not a plugin problem:** The Telegram MCP server delivers correctly. The message reaches Claude Code.
- **Not a dispatch problem:** The non-blocking dispatch protocol is correct — chat_dispatch.json writes are fast.
- **The problem is the single-threaded tool execution model** of Claude Code sessions. One tool at a time. No interrupts. No preemption.

---

## 2. Constraints

| Constraint | Detail |
|------------|--------|
| Claude Code architecture | Single-threaded tool execution, not modifiable |
| MCP protocol | Notifications are fire-and-forget, no ACK mechanism |
| Telegram Bot API | No message history or search — only real-time delivery |
| Grammy polling | Independent of Claude session, always running |
| Plugin source | Read-only (managed by Claude plugins system, cached at `~/.claude/plugins/cache/`) |
| Session model | One Claude session per Genesis Chat instance |

---

## 3. Solution Options

### Option A: Heartbeat Acknowledgment Pattern (Recommended)

**Concept:** After every tool call completes, Genesis Chat explicitly checks for and acknowledges any messages that arrived during the operation.

**Implementation:**
1. Add a behavioral rule to `~/AI/chat/CLAUDE.md`: after completing any tool call (especially writes), Genesis must scan the conversation context for any `<channel>` tags it hasn't responded to.
2. If unaddressed messages exist, respond to them immediately before continuing any other work.
3. Keep tool calls short — batch writes into single operations where possible.

**Pros:** Zero infrastructure. Pure behavioral change. Works within existing architecture.
**Cons:** Relies on model discipline. Doesn't prevent the delay, only ensures eventual response.
**Delay:** Messages still wait until current tool call finishes (typically <5 seconds for file writes).

### Option B: External Message Buffer (Recommended Complement)

**Concept:** A lightweight sidecar process captures all incoming Telegram messages independently of the Claude session, ensuring no message is ever lost.

**Implementation:**
1. Create `~/AI/core/telegram_buffer.py` — a simple process that:
   - Listens on a local port (e.g., 8201)
   - Receives message notifications (forwarded from plugin or duplicated via bot webhook)
   - Writes each message to `~/AI/state/telegram_inbox/{timestamp}_{chat_id}.json`
   - Marks messages as `delivered: false`
2. Genesis Chat reads `telegram_inbox/` at session start and after every tool call
3. When Genesis responds to a message, mark it `delivered: true`
4. Undelivered messages older than 30 seconds trigger a priority flag

**Problem:** The Telegram plugin is a closed MCP server — we can't modify it to forward messages to a sidecar. We'd need a second bot connection or a webhook proxy, which creates Grammy long-poll conflicts (Telegram allows only one active polling connection per bot token).

**Alternative approach:** Use the Telegram Bot API webhook mode instead of long-polling. Set webhook to a local endpoint that both the buffer and the MCP plugin can consume. But this requires modifying plugin behavior.

**Verdict:** Good concept but architecturally blocked by plugin immutability and single-bot-token constraint.

### Option C: Pre/Post Tool Call Hooks

**Concept:** Use Claude Code hooks to inject message-checking behavior around tool calls.

**Implementation:**
1. In `~/.claude/settings.json`, add a `PostToolUse` hook that writes a signal file when a tool call completes
2. A watcher process detects the signal and checks for pending Telegram messages
3. If pending messages exist, write them to a priority file that Genesis Chat reads

**Problem:** Hooks execute shell commands but can't inject content back into the Claude session's conversation. They can write files, but Genesis still needs to read those files — and it can only do that on its next "turn" after the tool completes, which is exactly when it would have seen the system-reminder anyway.

**Verdict:** Hooks can't solve the core timing problem. They execute alongside tool calls but can't interrupt the session.

### Option D: Dual-Session Architecture

**Concept:** Run two Claude sessions — one for conversation (never does tool calls), one for operations (all file writes).

**Implementation:**
1. **Session 1 (Listener):** Genesis Chat in pure conversation mode. No Write, Edit, or Bash tools. Only uses `reply` and `react` from the Telegram MCP. Responds instantly to every message.
2. **Session 2 (Worker):** Receives dispatch instructions via file (chat_dispatch.json). Does all file operations. Writes results to chat_results/.
3. Communication: Session 1 writes dispatch requests to a file. Session 2 polls for dispatch files. Results flow back through chat_results/.

**Pros:** Conversation session is NEVER blocked by tool calls. Zero message drop risk. Clean separation of concerns. Aligns with existing non-blocking dispatch philosophy.
**Cons:** Two concurrent Claude sessions. Coordination complexity. Session 2 needs its own lifecycle management.

**Verdict:** This is the architecturally correct solution. It matches the "think mode vs build mode" principle already in CLAUDE.md.

### Option E: Typing Indicator + Deferred Response

**Concept:** When a message arrives mid-operation, immediately send a typing indicator and queue a guaranteed response.

**Problem:** Can't send anything mid-tool-call. Same fundamental constraint.

**Verdict:** Doesn't work within current architecture.

---

## 4. Recommended Solution: Layered Approach

### Layer 1: Behavioral Guard (Immediate — Zero Cost)

Add to `~/AI/chat/CLAUDE.md`:

```markdown
## MESSAGE PRIORITY RULE (Permanent)

After completing ANY tool call, before doing anything else:
1. Scan the full conversation context for <channel> tags from Telegram
2. If any message has not been responded to, respond to it NOW
3. Only after all messages are acknowledged, continue with planned work

When multiple messages arrived during a tool call:
- Respond to each one, oldest first
- If they're part of one thought, respond holistically
- Never skip a message because "the later one supersedes it"

Keep tool calls SHORT:
- Prefer single Write calls over multiple sequential writes
- Batch related file operations
- If a dispatch needs 3 file writes, combine into one worker call
```

### Layer 2: Message Receipt Tracking (Near-Term)

Add a simple tracking mechanism to Genesis OS (localhost:8200):

1. **New endpoint:** `POST /api/telegram/received` — logs every incoming message with timestamp and chat_id
2. **New endpoint:** `GET /api/telegram/unresponded` — returns messages not yet marked as responded
3. **New endpoint:** `POST /api/telegram/responded` — marks a message as responded
4. **Plugin hook:** Configure a `PostToolUse` hook that calls `GET /api/telegram/unresponded` and writes results to `~/AI/state/telegram_pending.json`
5. **Genesis Chat reads** `telegram_pending.json` after every tool call

This creates a safety net — even if behavioral discipline fails, there's a mechanical check.

### Layer 3: Dual-Session (Future — When Scale Demands)

When message volume or operation complexity makes Layers 1-2 insufficient:

1. Split Genesis Chat into Listener (conversation-only) and Operator (file operations)
2. Listener session has no file-writing tools — can never be blocked
3. Operator session is a worker pool managed by the agent loop
4. This is the natural evolution of the existing dispatch architecture

---

## 5. Implementation Plan

### Phase 1: Behavioral Guard (Today)

1. Add MESSAGE PRIORITY RULE to `~/AI/chat/CLAUDE.md`
2. Add instruction to minimize tool call duration
3. Test by sending messages during file operations

### Phase 2: Mechanical Safety Net (This Week)

1. Add `/api/telegram/received`, `/unresponded`, `/responded` to Genesis OS
2. Wire up a PostToolUse hook to check for pending messages
3. Genesis Chat reads pending file after each tool call
4. Test with rapid-fire messages during heavy dispatch sequences

### Phase 3: Dual-Session (When Needed)

1. Design the Listener/Operator split
2. Define communication protocol (file-based, matching existing patterns)
3. Build lifecycle management for the Operator session
4. Migrate Genesis Chat to Listener-only mode

---

## 6. Risk Assessment

| Risk | Mitigation |
|------|------------|
| Behavioral rule gets ignored under heavy context | Layer 2 mechanical check catches it |
| Genesis OS endpoint adds latency | Endpoint is local, <10ms |
| Dual-session coordination bugs | Only implement when Layers 1-2 prove insufficient |
| Messages during very long tool calls (>30s) | Should not happen — Genesis Chat doesn't do heavy operations. If it does, that's a dispatch discipline violation |

---

## 7. Key Insight

The real fix isn't technical — it's architectural discipline. Genesis Chat should almost never be doing tool calls that take more than 1-2 seconds. The non-blocking dispatch protocol already says: write to chat_dispatch.json and return immediately. If Genesis Chat is blocked for long periods, it's violating the dispatch protocol.

The message drop problem is a symptom of Genesis Chat doing work it should be dispatching. The behavioral guard (Layer 1) addresses both the symptom and the root cause. Layers 2-3 are safety nets for edge cases.

**The simplest fix that ensures no message is ever missed:** Enforce that Genesis Chat's tool calls are always <2 seconds (just dispatch writes), and add a post-tool-call message scan rule. Combined, these make the window for message pileup negligibly small and guarantee every message gets acknowledged.
