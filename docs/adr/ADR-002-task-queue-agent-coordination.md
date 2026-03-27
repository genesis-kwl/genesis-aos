# ADR-002: Task Queue Agent Coordination Model

**Status:** Accepted
**Date:** 2026-03-11
**Deciders:** Kyuwon (Operator), GPT (Architect)
**Implemented by:** Claude Code

---

## Context

Genesis AOS coordinates multiple specialist agents (S1 Research, S2 Design, S3 Copy+SEO, S4 Build+QA) in a waterfall pipeline. Coordination requires: task dispatch, state tracking, gate approvals, interrupt handling, and output handoff between specialists.

The current implementation uses a JSON-backed task queue (`task_queue.json`) polled by `agent_daemon.py`, with operator gates enforced via Telegram commands. This is a centralized, file-based coordination model.

Google's Agent-to-Agent (A2A) protocol offers a decentralized alternative where agents communicate directly with each other via standardized messages. The question is whether Genesis should adopt A2A for internal agent coordination, external agent communication, or both.

## Options Considered

### Option A: Task Queue for All Coordination (current)

- `task_queue.py` provides CRUD operations with atomic JSON writes.
- `agent_daemon.py` polls every 10 seconds, picks highest-priority pending task, spawns `specialist_runner.py`.
- Waterfall auto-creation: S1 done → create S2 (gate_locked on G2), etc.
- Operator gates (G1-G6) enforced in `project_state.json`, unlocked via `/approve` Telegram commands.
- `runtime_state.py` provides interrupt flags and PID registry for emergency stop.
- **Strength:** Single source of truth. All state is inspectable in JSON files. Dashboard reads the same files. Operator has full visibility.
- **Strength:** Proven in production — Tom's Tours USA completed full S1→S4 pipeline.

### Option B: A2A for Internal Coordination

- Specialists communicate directly via A2A protocol.
- Each specialist becomes an independent A2A agent with its own endpoint.
- **Risk:** Specialists are stateless Claude API calls, not persistent services. They don't have endpoints — `specialist_runner.py` makes a one-shot API call and exits. A2A requires agents that can receive messages.
- **Risk:** Gate enforcement would need to move from centralized `project_state.json` checks to distributed message validation. Operator approval flow becomes harder to enforce.
- **Risk:** Interrupt handling (`/stop`, `/pause`) currently sets one flag in `runtime_state.json`. With A2A, each agent would need its own interrupt mechanism.
- **Risk:** Debugging becomes harder — instead of reading one `task_queue.json`, you'd need to trace message flows between agents.

### Option C: Hybrid — Task Queue Internal, A2A External

- Keep task queue for internal agent coordination (specialists, daemon, operator).
- Reserve A2A for future external agent communication (Phase 5) — e.g., Genesis communicating with other AI systems, client-facing agents, or partner services.
- **Benefit:** No disruption to working internal coordination.
- **Benefit:** A2A is designed for inter-system communication, which is exactly the Phase 5 use case.

## Decision

**Genesis uses the task queue for internal agent coordination. A2A is reserved only for external agent communication in Phase 5.**

## Rationale

1. **Architecture fit.** Genesis specialists are not persistent agents — they are one-shot Claude API calls orchestrated by `specialist_runner.py` and dispatched by `agent_daemon.py`. A2A assumes agents that can receive and respond to messages over time. The task queue model (enqueue → poll → execute → complete) matches the actual execution pattern.

2. **Centralized state is a feature.** The task queue provides a single inspectable file (`task_queue.json`) that the operator, dashboard, health checks, and daemon all read. This is essential for:
   - Operator visibility: `/task list` shows all tasks with status icons.
   - Dashboard display: `execution_state.json` is derived from task queue state.
   - Health checks: `system_health.py` detects orphaned tasks, stale states.
   - Debugging: `cat task_queue.json | python3 -m json.tool` shows everything.

3. **Gate enforcement simplicity.** The current gate model is: task has `gate_id` → daemon checks `project_state.json` → if gate not approved, task stays `gate_locked` → operator `/approve G{n}` unlocks it. This is three lines of code in `agent_daemon.py`. With A2A, gate enforcement would require intercepting messages between agents, adding middleware, and handling the case where an agent sends a message before the gate is approved.

4. **Interrupt safety.** The current model: `runtime_state.py` sets `interrupt_requested=True` → daemon checks flag before each task and every `CHECK_INTERVAL` seconds during execution → all subprocess PIDs are registered and can be killed. This is atomic and immediate. A2A would require each agent to independently check for interrupts or implement a cancellation protocol.

5. **A2A serves a different purpose.** A2A is designed for cross-system agent communication — agents in different organizations or runtime environments discovering and communicating with each other. Genesis's internal specialists all run on the same Mac Mini, share the same filesystem, and are orchestrated by a single daemon. A2A's service discovery, authentication, and message transport are overhead for this use case but essential for Phase 5 external communication.

## Consequences

### Positive

- Internal coordination remains simple, inspectable, and battle-tested.
- No migration risk to the working specialist pipeline.
- Operator retains full control via Telegram gate commands.
- A2A adoption in Phase 5 is clean — it handles a different concern (external) with no overlap.

### Negative

- Internal agents cannot be independently addressed by external systems until Phase 5.
- If a specialist pipeline grows beyond the current waterfall (e.g., parallel specialist execution, dynamic routing), the task queue model may need enhancement (priority queues, dependency graphs). This is manageable within the current architecture.

### Neutral

- The task queue's 10-second poll interval is acceptable for current workloads (specialist runs take 1-5 minutes each). If sub-second dispatch is needed, the daemon can switch to file system watching or reduce the interval.
- A2A client/server implementation is deferred to Phase 5 planning.
