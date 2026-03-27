# Genesis AOS — Architecture Reference
*Version 4.0 — March 2026*
*This document is the canonical architectural reference. Read before modifying any core file.*

---

## Architecture Governance

The Genesis architecture is governed by the principles defined in:

`docs/GENESIS_PRINCIPLES.md`

All architectural decisions and implementations must comply with these principles.
Before modifying any core file, read and confirm alignment with the principles.

---

## What Genesis AOS Is

Genesis Core AOS is the Founder's operating system.
It serves the Founder. It has no authority of its own.
It is not an agent, chatbot, assistant, agency, or specialist role.

Genesis is the intelligence. It thinks, routes, governs, and remembers.
Work gets dispatched to instances. Genesis stays available for the Founder.

Genesis provides:
- Intelligence (Claude Opus — subscription only)
- Routing and orchestration
- Governance and approvals
- Memory and knowledge
- Logging and traceability
- Execution discipline

---

## System Architecture

```
Kyuwon Lee — Founder, sole authority
│
├── Genesis (the OS) — ~/AI/
│   The intelligence. Self-maintains: memory, nerve, identity,
│   governance, awareness. Always available. Dispatches work.
│   Handles governance + system-level changes directly.
│
├── Instances (spawned via claude -p)
│   └── Ad-hoc instances — spawned from need, destroyed when done
│
│   Each instance = its own Opus session via Claude Code CLI.
│   Spawned from need, not from an org chart.
│
├── Shared State
│   ├── conversation_store (SQLite) — cross-surface memory
│   ├── nerve (genesis_stream.jsonl) — shared awareness
│   ├── awareness.md — live bloodstream, refreshed every 60s
│   ├── memory (genesis_memory.db) — long-term memory
│   └── identity (genesis_identity.txt) — loaded by ALL instances
│
├── Genesis OS (Python, localhost:7100) — infrastructure service
│   Nerve, memory, builds, routing, logging
│
├── Local (Ollama) — offline fallback only
│
External (Founder operates personally):
  GPT + DeepResearch + Codex — strategy, brainstorming
```

Direction flows: Founder → Genesis. Founder decides.
Genesis dispatches. Shared state keeps everything connected.

---

## Critical Rules

1. **Genesis is the OS, not a worker.** It dispatches, tracks, verifies, and reports.
2. **Instances are spawned from need.** No permanent org chart. Work defines structure.
3. **All build work goes to ad-hoc instances.** Genesis Pro was archived 2026-03-22.
4. **Genesis never writes code inline.** All build work is dispatched to instances.
5. **Shared state is the circulation.** Files are the blood. Every surface reads and writes to them.
6. **One model: Opus.** Claude Code via API is NEVER permitted — subscription only.

---

## File Structure

```
~/AI/                          # Genesis Core AOS (the OS)
├── core/                           # OS kernel
│   ├── genesis_os.py               # Main OS
│   ├── genesis_stream.py           # Awareness stream
│   ├── genesis_memory.py           # Memory module
│   ├── genesis_channel.py          # Web channel (localhost:7600)
│   ├── conversation_store.py       # Cross-surface memory
│   ├── model_router.py             # LLM routing
│   └── machine_lock.py             # Hardware-bound lock
├── config/                         # Configuration
├── state/                          # Live state
│   ├── awareness.md                # THE BLOODSTREAM
│   ├── genesis_stream.jsonl        # The nerve
│   ├── genesis_identity.txt        # Canonical identity
│   └── chronicle.jsonl             # Chronicle journal
├── docs/                           # Governance
│   ├── GENESIS_PRINCIPLES.md       # 9 locked principles
│   ├── GENESIS_BOOK.md             # The Genesis Book (sacred)
│   ├── INDEX.md                    # Master file registry
│   └── adr/                        # Architecture Decision Records
├── roadmap/                        # Session control
├── knowledge/                      # Knowledge base
├── tools/                          # Tools library
└── archive/                        # Archived files

~/AI/archive/genesis-pro_archived_2026-03-22/  # Archived build workspace (retired 2026-03-22)
```

---

## Architectural Principles

System-level principles that govern all Genesis development are defined in:
`docs/GENESIS_PRINCIPLES.md`

Significant architectural decisions are formally recorded as Architecture Decision Records (ADRs):

```
docs/adr/
```

| ADR | Decision |
|-----|----------|
| [ADR-001 — MCP Client Strategy](docs/adr/ADR-001-mcp-client-strategy.md) | Genesis implements an MCP client to consume the MCP ecosystem while retaining existing custom Python tools. |
| [ADR-002 — Task Queue Agent Coordination](docs/adr/ADR-002-task-queue-agent-coordination.md) | Genesis uses a task queue for internal agent coordination. A2A protocol is reserved for external systems in Phase 5. |
| [ADR-003 — Sovereign AI Operating System Identity](docs/adr/ADR-003-sovereign-ai-os-identity.md) | Genesis is defined as a sovereign AI operating system — private, local, persistent, and owned by the user. |

**Rule:** New architectural changes must create a new ADR rather than silently modifying architecture. If a decision contradicts an existing ADR, the new ADR must explicitly supersede it.

---

## North Star

Genesis is the machine that builds the machines.
The Founder sets direction. Genesis dispatches, tracks, and delivers.
