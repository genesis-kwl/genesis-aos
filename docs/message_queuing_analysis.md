# Message Queuing During Tool Calls — Analysis & Design

**Date:** 2026-03-26
**Task:** t_20260326_014
**Status:** Design only — no build
**Prior art:** ~/AI/docs/design/message_drop_fix.md (BUG-1, 2026-03-25)

---

## 1. Problem Statement

Genesis Chat runs as a Claude CLI session with `--channels plugin:telegram@claude-plugins-official` in tmux. When Claude is mid-tool-call (Write, Edit, Bash, Read, memory operations, dispatch writes), it cannot process new incoming MCP notifications. Telegram messages that arrive during this window:

- Are received by the Grammy bot (polling runs independently)
- Are delivered as MCP notifications (`notifications/claude/channel`)
- Queue as `<channel>` system-reminder tags in the conversation context
- But Claude **cannot see or act on them** until the current tool call completes

This is a **structural constraint** of Claude Code's single-threaded execution model, not a bug in the plugin or in Genesis behavior.

---

## 2. Investigation Findings

### Q1: Does the Telegram plugin have built-in message buffering/queuing?

**Finding: No built-in buffering. Fire-and-forget delivery.**

Examined the plugin source at `~/.claude/plugins/cache/claude-plugins-official/telegram/0.0.4/server.ts`. The delivery path is:

```
Grammy bot.on('message:text') → gate() access check → handleInbound()
  → mcp.notification({ method: 'notifications/claude/channel', params: {...} })
```

Key observations from the source:
- `mcp.notification()` (line 925-947) is fire-and-forget. No ACK, no retry, no queue.
- Grammy's long-polling runs on its own event loop, independent of Claude's tool execution state. Messages are always received by Grammy.
- The MCP SDK's `Server.notification()` writes to stdout (StdioServerTransport). Claude Code reads these from the plugin's stdout and appends them to the conversation context.
- There is **no message buffer, retry queue, or delivery confirmation** in the plugin. Once `mcp.notification()` fires, the plugin considers the message delivered.
- The plugin sends a typing indicator (`sendChatAction`) and optional ack reaction on receipt — these happen regardless of Claude's state.

**The good news:** Messages are NOT lost. Claude Code receives them and they appear as `<channel>` tags in context. The problem is **latency of acknowledgment**, not message loss. Claude simply can't respond until the tool call finishes.

**Caveat:** In extremely long conversations, older `<channel>` tags could theoretically be pruned during context compression. This is a low-probability edge case but worth noting.

### Q2: Can tool calls be made shorter programmatically?

**Finding: Partially. Behavioral discipline is the primary lever. No hard timeout exists.**

Claude Code has no configurable timeout per tool call. The tool execution model is:
1. Claude decides to call a tool
2. Tool executes to completion (or system timeout — 2 min for Bash, varies by tool)
3. Result returns to Claude
4. Claude generates next response (now sees queued messages)

**What can be shortened:**

| Tool | Typical Duration | Can Shorten? | How |
|------|-----------------|--------------|-----|
| Write/Edit | <500ms | Already fast | N/A |
| Read | <200ms | Already fast | N/A |
| Bash (dispatch) | 1-5s | Yes | Use `python3 ~/AI/tools/chat_dispatch_append.py` instead of curl chains |
| Bash (curl to 8200) | 500ms-2s | Yes | Batch multiple API calls into one |
| Memory writes | 1-3s | Yes | Batch into single operation |
| Agent (subagent) | 10s-5min | **This is the problem** | Should never be used in chat session |
| WebFetch/WebSearch | 5-30s | Hard to shorten | Should be dispatched, never done in chat |

**The critical insight:** Genesis Chat should almost never execute tool calls longer than 2 seconds. The dispatch protocol already mandates this — write to `chat_dispatch.json` and return immediately. If a tool call takes >2s in Genesis Chat, it's a dispatch discipline violation.

**Programmatic enforcement options:**
- A `PreToolUse` hook could reject certain tools entirely (e.g., block `Agent`, `WebFetch`, `WebSearch` from the chat session)
- A `PostToolUse` hook with a timing check could flag long operations
- Neither can actually interrupt a running tool call

### Q3: Can the 8200 server poll Telegram independently during tool calls?

**Finding: Architecturally blocked by Telegram's single-consumer constraint.**

Telegram's Bot API allows **only one active getUpdates (long-polling) connection per bot token**. If a second consumer tries to poll, it gets a 409 Conflict error. The plugin already handles this (server.ts lines 958-994).

**Options examined:**

| Approach | Feasible? | Why/Why Not |
|----------|-----------|-------------|
| 8200 polls Telegram directly | **No** | 409 Conflict — Grammy already holds the poll |
| Second bot token | **No** | Different bot = different chat. Messages sent to the original bot wouldn't reach the second. |
| Telegram webhook mode | **Theoretically yes** | Webhooks push to an HTTP endpoint. Could fan-out to both the MCP plugin and 8200. But plugin source is read-only — can't modify it to use webhooks instead of long-polling. |
| Intercept Grammy's updates | **No** | Plugin runs as a subprocess. No IPC channel available. |
| Read plugin stdout | **No** | Claude Code owns the stdin/stdout pipe to the plugin. |

**What 8200 CAN do (and already does):**

The Genesis OS v2 already has `/api/telegram/received`, `/api/telegram/unresponded`, and `/api/telegram/responded` endpoints (lines 900-959 of genesis_os_v2.py). However, these require something to **push** message receipts to 8200. Currently nothing does — the plugin fires `mcp.notification()` to Claude Code, not to 8200.

**The gap:** There is no mechanism to notify 8200 when a Telegram message arrives. The plugin doesn't call any external endpoint, and we can't modify it.

### Q4: Could a secondary watcher process monitor messages and write to telegram_pending.json?

**Finding: Yes — this is the most feasible external mechanism, but with constraints.**

**Option A: Hook-based watcher (already partially implemented)**

The `PostToolUse` hook (`~/AI/tools/check_telegram_pending.sh`) calls `GET /api/telegram/unresponded` after every Write/Edit tool call. This works **if** 8200 knows about the messages.

**Gap:** Nothing currently pushes message receipts to 8200. The 8200 endpoints exist but have no feeder.

**Option B: Grammy event forwarding (plugin modification)**

Add a line to `handleInbound()` in server.ts that also POSTs to `localhost:8200/api/telegram/received`. This is the cleanest solution but **blocked** — the plugin source at `~/.claude/plugins/cache/` is managed by Claude's plugin system and would be overwritten on update.

**Option C: Filesystem-based watcher**

The plugin writes downloaded photos/attachments to `~/.claude/channels/telegram/inbox/`. A watcher on this directory would catch media messages but NOT text-only messages.

**Option D: Bot API getUpdates offset trick**

Not feasible — Grammy consumes updates and advances the offset. A second consumer would either conflict or miss messages.

**Option E: Network-level interception**

A local HTTP proxy could intercept Grammy's long-poll responses (which contain the raw Telegram updates), parse them, and forward to 8200. This is technically possible but fragile, complex, and breaks if the plugin changes its network behavior.

**Option F: Claude Code hook + context inspection**

A `PreToolUse` hook fires BEFORE a tool executes. It could:
1. Run a script that reads the Claude session's current context (if exposed)
2. Extract any `<channel>` tags
3. Forward them to 8200

**Problem:** Hooks don't have access to the conversation context. They only receive tool-call metadata (tool name, file path, etc.).

---

## 3. Feasible Solutions — Ranked by Complexity

### Tier 1: Zero Infrastructure (Behavioral Only) — ALREADY IMPLEMENTED

**What:** MESSAGE PRIORITY RULE in `~/AI/chat/CLAUDE.md` (lines 196-214)
**How it works:** After every tool call, Genesis Chat scans for unresponded `<channel>` tags before doing anything else. Tool calls are kept under 2 seconds.
**Effectiveness:** High for normal operation. Fails when tool calls are unexpectedly long (e.g., slow network, large file write, accidental Agent spawn).
**Status:** Live since 2026-03-25.

### Tier 2: PostToolUse Hook Safety Net — PARTIALLY IMPLEMENTED

**What:** `check_telegram_pending.sh` runs after Write/Edit, queries 8200 for unresponded messages, writes `telegram_pending.json`.
**Gap:** The 8200 `/api/telegram/received` endpoint has no feeder. Nothing pushes incoming message data to it.
**Fix needed:** A mechanism to feed message arrivals to 8200. See Tier 3.
**Status:** Hook exists but endpoints are empty. Partially implemented.

### Tier 3: Plugin-Adjacent Message Feeder — NEW DESIGN

**Concept:** Since we can't modify the plugin, we feed 8200 from the only observable signal: Grammy's ack reaction.

When `access.json` has `ackReaction` set, the plugin sends a reaction on every received message. We can't intercept this, but we CAN:

1. **Use Telegram Bot API `getUpdates` with allowed_updates filter** — No, single consumer.
2. **Use a Telegram user-bot (MTProto)** to watch the chat and detect incoming messages. This runs independently of the bot API.

**Simpler approach: stdin sniffer**

The plugin writes to stderr on errors. It writes to stdout (MCP protocol). A wrapper script could:
```bash
# Instead of Claude launching the plugin directly, launch via a tee-like wrapper
# that copies MCP notifications to a local file/pipe
```
**Problem:** Claude Code launches the plugin subprocess internally. We don't control the launch command.

**Simplest viable approach: Pre-hook context dump**

Actually, we have a simpler option that doesn't require feeding 8200 at all:

```
PreToolUse hook → saves current timestamp to a marker file
PostToolUse hook → compares timestamps, if >2s elapsed, writes PRIORITY alert to telegram_pending.json with "check context for <channel> tags"
```

This doesn't detect specific messages but creates a **behavioral prompt** — a file that Genesis Chat's MESSAGE PRIORITY RULE can reference.

**Complexity:** Low. Two small hook scripts.
**Effectiveness:** Medium. Creates urgency signal but doesn't capture actual message content.

### Tier 4: Dual-Session Architecture — FUTURE

**Concept:** Two Claude sessions:
- **Listener** (conversation-only, no file tools) — never blocked, always responsive
- **Operator** (file operations) — handles all dispatched work

**How:**
1. Listener session: `claude --channels plugin:telegram@claude-plugins-official` with tools restricted to `reply`, `react`, `edit_message`, `Read` only
2. Operator session: standard CLI worker, polls `chat_dispatch.json`
3. Communication: Listener writes dispatch requests to `chat_dispatch.json`. Operator writes results to `chat_results/`.

**Implementation sketch:**
```
# Listener (pure conversation)
claude --dangerously-skip-permissions \
  --channels plugin:telegram@claude-plugins-official \
  --allowedTools "reply,react,edit_message,Read" \
  --name genesis-chat-listener

# Operator (builder)
# Managed by agent loop, spawned per-task
claude -p "Read task from chat_dispatch.json and execute"
```

**Key question:** Does Claude CLI support `--allowedTools` to restrict available tools? If not, tool restriction must be behavioral (via CLAUDE.md instructions). This reduces the guarantee — the Listener might still call Write/Edit if it "decides to."

**Alternative:** Use a separate CLAUDE.md for the Listener that explicitly says "you have NO file-writing tools. You cannot call Write, Edit, Bash, Agent, or any tool that modifies the filesystem."

**Complexity:** High. Two sessions, lifecycle management, coordination protocol.
**Effectiveness:** Very high. Eliminates the root cause entirely.

### Tier 5: MTProto User-Bot Watcher — FUTURE/COMPLEX

**Concept:** A separate process using Telegram's MTProto protocol (not Bot API) watches the chat as a "user" and forwards messages to 8200.

**How:** Libraries like `telethon` (Python) or `gramjs` (Node) connect as a user account, not a bot. They see the same chat. No conflict with Grammy's bot polling.

**Implementation:**
1. Authenticate once with the Founder's phone number (or a second account added to the group/chat)
2. Watch for messages in the bot's chat
3. POST each message to `localhost:8200/api/telegram/received`
4. 8200 now has real-time message data
5. PostToolUse hook works as designed

**Complexity:** High. Requires MTProto auth, session management, a running daemon.
**Effectiveness:** Very high. 8200 gets message data in real-time, completely independent of Claude's tool execution state.
**Risk:** Telegram's TOS is ambiguous on user-bot usage. Account ban risk if detected.

---

## 4. Recommendation

| Priority | Solution | Status | Effort | Impact |
|----------|----------|--------|--------|--------|
| **1** | MESSAGE PRIORITY RULE (behavioral) | Done | 0 | High |
| **2** | Pre/Post hook timing alert | Design ready | 1h | Medium |
| **3** | Tool restriction via CLAUDE.md (no Agent/WebFetch in chat) | Write rule | 10min | High |
| **4** | Dual-session (Listener + Operator) | Design needed | 1-2 days | Very High |
| **5** | MTProto watcher feeding 8200 | Not started | 2-3 days | Very High |

**Immediate action (zero-cost):** Add explicit tool restrictions to `~/AI/chat/CLAUDE.md`:
```
NEVER use these tools in Genesis Chat: Agent, WebFetch, WebSearch, Bash (for anything >2s)
These tools cause long blocking periods. Dispatch the work instead.
```

**Next step:** Implement the Pre/PostToolUse timing alert (Tier 3 simplest approach). This creates a mechanical backstop for behavioral discipline failures.

**Strategic goal:** Dual-session architecture (Tier 4). This is the only solution that eliminates the root cause rather than mitigating symptoms. It aligns with the existing "think mode never builds" principle.

---

## 5. What This Analysis Does NOT Cover

- Message loss due to context compression (separate investigation needed)
- Grammy 409 conflicts when multiple Claude sessions compete for the bot token
- Group chat message handling (currently only DMs are primary)
- Rate limiting on Telegram's side (unlikely at current volume)

---

## 6. Key Insight

The message queuing problem is fundamentally a **separation of concerns** violation. Genesis Chat is supposed to think and talk. When it does file operations (even "quick" ones like dispatch writes), it temporarily becomes a builder — and in that window, it's deaf.

The existing mitigation (MESSAGE PRIORITY RULE + PostToolUse hook) handles the common case well. The dispatch protocol already minimizes tool call duration. The remaining risk is:
1. Accidental use of long-running tools (Agent, WebSearch)
2. Unexpected latency on normally-fast operations (network issues, disk I/O)
3. Multiple rapid messages during even short tool calls

For (1), add explicit tool bans. For (2), the timing alert hook helps. For (3), only the dual-session architecture fully solves it.
