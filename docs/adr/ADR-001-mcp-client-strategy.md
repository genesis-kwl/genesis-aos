# ADR-001: MCP Client Strategy

**Status:** Accepted
**Date:** 2026-03-11
**Deciders:** Kyuwon (Operator), GPT (Architect)
**Implemented by:** Claude Code

---

## Context

Genesis AOS has 60+ custom tools (`~/AI/tools/`) providing specialist execution, task queue management, Telegram integration, billing gates, health checks, and more. These tools are deeply integrated with Genesis internals — they read/write shared state files (`task_queue.json`, `execution_state.json`, `runtime_state.json`), enforce governance rules, and operate within the launchd service mesh.

The Model Context Protocol (MCP) is emerging as a standard for tool interoperability between AI systems. Genesis needs to decide how to participate in the MCP ecosystem.

Three possible approaches exist:

1. **Wrap Genesis tools as MCP servers** — expose existing tools via MCP for external consumption.
2. **Add an MCP client to Genesis** — consume external MCP servers to extend Genesis capabilities.
3. **Full MCP migration** — rewrite all tools as MCP servers and use MCP as the internal tool protocol.

## Options Considered

### Option A: MCP Adapter Layer (expose tools as MCP servers)

- Wrap existing custom tools behind MCP server interfaces.
- External agents (Claude Desktop, other MCP clients) could call Genesis tools.
- **Risk:** Exposes internal state manipulation (task queue writes, execution state, runtime interrupts) to external callers. Violates the OS boundary policy (`GENESIS_OS_BOUNDARY_POLICY.md`) which states child agents may not modify governance, routing, or core memory. External MCP clients would bypass Genesis governance entirely.
- **Risk:** Requires building and maintaining a translation layer for 60+ tools, many of which have complex internal dependencies.
- **Risk:** Security surface expands significantly — `api_bridge.py` already has CORS `*` on localhost; MCP would extend this further.

### Option B: MCP Client (consume external MCP servers)

- Genesis adds an MCP client that can connect to external MCP servers.
- Existing custom tools remain unchanged — no wrapping, no migration.
- External capabilities (web search, file system, database, third-party APIs) become available to Genesis agents via MCP.
- Genesis governance layer (`governance.json`, `billing_gate.py`) can gate MCP calls the same way it gates cloud API calls.
- **Benefit:** Zero disruption to existing tool chain. Additive only.
- **Benefit:** Genesis retains full control — MCP servers are consumed, not exposed.

### Option C: Full MCP Migration

- Rewrite all tools as MCP servers. Use MCP as the internal protocol.
- **Risk:** Massive rewrite of working infrastructure. Every tool would need a server wrapper, schema definition, and transport layer.
- **Risk:** Internal tools like `runtime_state.py` (interrupt flags, PID registry) and `execution_tracker.py` (atomic JSON writes) rely on direct file access and sub-second latency. MCP adds transport overhead and serialization that is unnecessary for local operations.
- **Risk:** Breaks the launchd service mesh — `agent_daemon.py` imports `task_queue`, `execution_tracker`, `error_log`, `heartbeat`, and `runtime_state` directly as Python modules.

## Decision

**Genesis will add an MCP client and consume MCP servers. Existing custom tools remain as-is.**

## Rationale

1. **Sovereignty preservation.** Genesis is a sovereign AI OS (`GENESIS_FOUNDATION_RETROFIT.md`). Exposing internal tools via MCP would allow external agents to bypass the governance layer, violating the control chain: `Kyuwon → Genesis OS → Child Agents`. Consuming MCP servers keeps Genesis as the authority — it decides what to call, when, and with what permissions.

2. **Working tools stay working.** The current tool chain (specialist runner, agent daemon, task queue, execution tracker, billing gate, heartbeat, etc.) is battle-tested and running in production on the Tom's Tours USA project. Wrapping or rewriting introduces regression risk with zero functional gain for internal operations.

3. **Governance integration.** MCP client calls can be routed through existing governance checks — `billing_gate.py` for cost-bearing calls, `governance.json` approval requirements for external sends, rate limits for API calls. This is trivial with a client (add a check before the call) but complex with a server (every inbound MCP request would need auth/governance middleware).

4. **Incremental adoption.** Adding an MCP client is additive. It can be introduced in a single tool without touching the rest of the system. External MCP servers for web search, databases, or third-party APIs extend Genesis capabilities without architectural disruption.

5. **Local-first principle.** Internal tools use direct Python imports and atomic file writes — zero network overhead. MCP's transport layer (stdio/SSE/HTTP) is designed for cross-process communication. Using it internally would add latency and complexity to operations that currently take milliseconds.

## Consequences

### Positive

- Genesis gains access to the growing MCP server ecosystem without rewriting internals.
- Governance layer remains the single authority for all tool invocations — internal and external.
- No migration risk to production workloads.
- MCP client can be gated behind operator approval (same pattern as `billing_gate.py`).

### Negative

- Genesis tools are not discoverable by external MCP clients. If external tool exposure is needed later, a selective MCP server layer would need to be built for explicitly approved tools only.
- Two tool paradigms coexist: custom Python tools (internal) and MCP servers (external). Developers must understand both.

### Neutral

- No changes to existing launchd services, state files, or the specialist pipeline.
- Phase 5 (external agent communication via A2A) is unaffected — A2A handles agent-to-agent protocol, MCP handles tool access. These are complementary, not competing.
