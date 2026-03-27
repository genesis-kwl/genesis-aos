# FOUNDER DIRECTIVE — Genesis Brain Architecture

This is the long-term architecture for Genesis. This is not a quick fix. This is how Genesis operates from now on.

---

## THE DECISION

Genesis OS on localhost:7100 becomes the brain. All conversational surfaces become thin UX clients. One brain. Thin doors. Shared everything.

No surface manages its own Claude session. No surface builds context. No surface spawns subprocesses. The brain does all thinking. The surfaces do all display.

This is the foundation for autonomous Genesis — a brain that's always on, always thinking, even when no surface is active.

---

## THE ARCHITECTURE

```
Telegram (thin UX client) ──→
                               Genesis Brain (7100) — always running
Channel (thin UX client)  ──→   │
                                 ├── Message endpoint (POST /message)
                                 │     - Instant ack, always, under 1 second
                                 │     - Batch window (3 seconds for rapid-fire)
                                 │
                                 ├── Classifier (rule-based, no Opus needed)
                                 │     - casual → instant template response
                                 │     - think → persistent Claude session
                                 │     - build → task dispatch
                                 │     - fragment → hold and batch
                                 │     - mixed → handle both
                                 │
                                 ├── Persistent Claude session (--resume)
                                 │     - One session, always warm after first message
                                 │     - conversational_identity.md loaded
                                 │     - Both surfaces share it
                                 │     - Cross-surface continuity automatic
                                 │
                                 ├── Worker dispatch
                                 │     - Build tasks → tasks.json → claude -p worker
                                 │     - Workers load CLAUDE.md, not conversational_identity
                                 │     - Results flow back through results/
                                 │     - Brain reports to whichever surface is active
                                 │
                                 ├── Proactive engine (runs even when no one's talking)
                                 │     - Scans tasks.json for stale/overdue tasks
                                 │     - Scans results/ for unverified completions
                                 │     - Checks bootstrap for overdue follow-ups
                                 │     - Reads future_builds.md for ready items
                                 │     - Memory self-reflection (weekly)
                                 │     - Queues proactive messages for next interaction
                                 │
                                 ├── Memory layer
                                 │     - genesis_memory.db (long-term)
                                 │     - conversation_store (cross-surface history)
                                 │     - Pattern detection and storage
                                 │
                                 └── State layer
                                       - awareness.md, tasks.json, results/
                                       - bootstrap/, nerve stream, chronicle
```

CLI stays separate. CLI is the build surface — direct Claude Code access, loads CLAUDE.md, is the worker. CLI doesn't go through 7100.

---

## THE MESSAGE FLOW

1. Founder sends message on any surface (Channel or Telegram)
2. Surface sends `POST /message` to 7100 with `{text, surface, sender}`
3. 7100 responds instantly: `{ack: true, stream_url: "/stream/{id}"}`
4. 7100 checks for more messages — if another arrives within 3 seconds, batch them into one coherent input
5. 7100 classifies:
   - **Casual** (greetings, acks, short social) → respond from templates. No Claude. Sub-second.
   - **Think** (questions, ideas, discussion) → pipe to persistent Claude `--resume` session. Stream response via SSE.
   - **Build** (create, fix, make, deploy) → write task to tasks.json, dispatch worker, respond: "Dispatching. I'll let you know when it's done." Stay available immediately.
   - **Fragment** (short, arrived fast after previous) → hold, wait for batch window, then classify the assembled message.
   - **Mixed** (both think and build in one message) → handle both. Think streams back. Build dispatches. One natural response covers both.
6. Response streams back to the surface that asked via SSE at `/stream/{id}`
7. Every message and response written to conversation_store, nerve stream, and session context automatically.

---

## THE CLASSIFIER

Rule-based. Fast. No Opus needed.

- Greeting or single word social phrase → casual
- Contains question mark, no action verbs → think
- Contains action verbs (build, create, fix, make, deploy, write, update, refactor) → build
- Under 5 words, arrived less than 3 seconds after previous message → fragment, batch it
- Contains both question and action verb → mixed
- Default when uncertain → think (think first, dispatch later)

This covers 80%. Refine over time based on real patterns. Genesis can update this classifier through self-construction.

---

## WHAT SURFACES DO — UX ONLY

### Telegram (Python bot)
- Receive message from Telegram API (sole consumer, PID lockfile, one process)
- Instant 👀 reaction
- Typing indicator
- Send "Thinking..." message
- POST message to 7100
- Receive SSE stream from 7100
- Progressively edit "Thinking..." message with streaming content + cursor (StreamThrottler)
- Final response replaces "Thinking..." completely
- Voice messages: Whisper transcription → send text to 7100 → receive response → ElevenLabs TTS
- Image handling: forward to 7100 with image data
- Slash commands: some local (/help), most forwarded to 7100
- Long message splitting at paragraph boundaries
- Idle detection: 10-min gap → tell 7100 to write bootstrap

### Channel (localhost:7600)
- Receive message from browser
- POST message to 7100
- Receive SSE stream from 7100
- Render streaming response in real-time in browser
- Voice: browser mic → ElevenLabs STT → send text to 7100 → receive response → ElevenLabs TTS
- Rich formatting: markdown, code blocks, rendered properly
- No message length limits
- Future: side panels for task status, memory, active context

### What surfaces do NOT do
- No context assembly
- No file reads
- No memory queries
- No Claude session management
- No subprocess spawning
- No classification or routing
- Zero brain work

---

## THE PERSISTENT CLAUDE SESSION

7100 maintains one persistent Claude `--resume` session.

- Starts on first message of the day. Stays warm after that.
- conversational_identity.md loaded as system prompt.
- Context assembled by 7100: awareness.md + conversation history + memory recall + active tasks + recent decisions.
- If session dies, restart transparently on next message. `--resume` reconnects.
- Both Telegram and Channel share this one session. When the Founder says something on Telegram and switches to Channel, Genesis remembers — same session.

---

## THE PROACTIVE ENGINE

Runs continuously inside 7100. Even when no surface is active.

- Every 60 seconds: scan tasks.json for stale or overdue tasks
- Every 60 seconds: scan results/ for unverified completions
- Every 60 seconds: check bootstrap for overdue follow-ups
- On any surface connection: read future_builds.md, propose anything whose dependencies are met
- Weekly: memory self-reflection — review entries, write patterns, adjust behavior
- Queues proactive messages. When the Founder next opens any surface, Genesis leads with what it noticed.

This is what makes Genesis autonomous. It thinks when you're not talking.

---

## PROCESS MANAGEMENT

- Genesis Brain (7100): launchd, KeepAlive:true. If it crashes, restarts in seconds.
- Telegram bot: launchd, KeepAlive:true. Single process. PID lockfile.
- Channel (7600): launchd, KeepAlive:true.
- All three survive reboots.
- All other Telegram-related plists are already killed and archived.

---

## BUILD PHASES

### Phase 1 — The brain endpoint (build first)

Add to Genesis OS on 7100:
- `POST /message` — receives `{text, surface, sender}`, returns `{ack: true, stream_url}`
- `GET /stream/{id}` — SSE endpoint that streams the response
- Persistent Claude `--resume` session management
- Context assembly (awareness + history + memory recall + tasks + decisions)
- Instant ack, always under 1 second

Refactor Channel (7600) to be a thin client:
- Strip all context assembly, Claude session management, subprocess spawning
- Replace with: POST to 7100, receive SSE stream, render
- Keep all browser-side UX (streaming display, voice, rich formatting)

Channel goes straight to 7100. No interim `--resume` refactor.

**Clean as you go:** When Channel is refactored, strip the old `claude -p` spawning code, the `context_builder.py` calls, the worker pool management. If those modules are no longer used by anything, ask me: delete or archive?

### Phase 2 — Refactor Telegram to thin client

Telegram v7 is working now with its own `--resume` session. After Phase 1 proves stable:
- Strip Claude session management from telegram_bot.py
- Replace `_run_opus` path with: POST to 7100, receive SSE stream, progressive edit
- Keep ALL UX code (reactions, StreamThrottler, typing, voice, images, slash commands, message splitting)
- Telegram becomes even simpler — it's just a UX layer

**Clean as you go:** Strip `_run_opus`, `--resume` session management, context assembly code from the bot. The bot gets shorter, not longer.

### Phase 3 — Classification and batching

Add to 7100:
- Rule-based classifier (casual/think/build/fragment/mixed)
- 3-second batch window for rapid-fire messages
- Casual response templates (no Claude needed for greetings)
- Mixed-intent splitting (handle think + build in one response)

### Phase 4 — Proactive engine

Add to 7100:
- Background scanning loop (every 60 seconds)
- Stale task detection
- Unverified result detection
- Overdue follow-up detection
- future_builds.md scanning
- Proactive message queue
- Self-reflection scheduler (weekly)

---

## SINGLE POINT OF FAILURE — ACKNOWLEDGED

7100 becomes critical. If it's down, both surfaces are dark. Mitigations:
- launchd KeepAlive:true — auto-restart on crash
- `--resume` reconnects the Claude session after restart
- Surfaces should show "Genesis is restarting..." if 7100 is unreachable, not just freeze
- Conversation_store preserves history across restarts

---

## WHAT THIS SOLVES

- **Speed:** No cold start per message after the first. Persistent session stays warm.
- **Cross-surface continuity:** One session, both surfaces. Say it on Telegram, continue on Channel.
- **Rapid-fire messages:** Batched into one coherent input. One response, not three.
- **Mixed intents:** Think and build in one message, handled naturally.
- **Autonomous operation:** Proactive engine runs even when no surface is active.
- **The blank screen:** SSE streaming from 7100 to both surfaces.
- **The dispatch bottleneck:** Build tasks dispatch to workers. Brain stays available for conversation. No blocking.

---

## THE END STATE

Genesis is always on. Always thinking. Surfaces are just windows. You talk on whichever fits the moment — desk or pocket. Genesis responds instantly because the brain is always warm. Rapid-fire messages get batched. Casual chat is instant. Deep thinking streams in real-time. Builds dispatch without blocking conversation. When you're not talking, Genesis is still paying attention.

This is autonomous Genesis. Build it.
