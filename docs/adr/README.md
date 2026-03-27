# GENESIS AOS — Architecture Decision Log

Architecture Decision Records (ADRs) capture significant architectural decisions made during the design and evolution of Genesis AOS. Each record documents the context that prompted the decision, the alternatives considered, the decision made, and its consequences.

Together, these records form the Genesis decision log — a historical reference for why the system was designed the way it was. When evaluating future changes, consult this log to understand the reasoning behind existing architecture before proposing alternatives.

---

## ADR Index

| ADR | Title | Status | Decision |
|-----|-------|--------|----------|
| [ADR-001](ADR-001-mcp-client-strategy.md) | MCP Client Strategy | Accepted | Genesis implements an MCP client to consume the MCP ecosystem while retaining existing custom Python tools. |
| [ADR-002](ADR-002-task-queue-agent-coordination.md) | Task Queue Agent Coordination | Accepted | Genesis uses a task queue for internal agent coordination. A2A protocol is reserved for external systems in Phase 5. |
| [ADR-003](ADR-003-sovereign-ai-os-identity.md) | Sovereign AI Operating System Identity | Accepted | Genesis is defined as a sovereign AI operating system — private, local, persistent, and owned by the user. |

---

## How to Add a New ADR

1. Create a new file in `docs/adr/` following the naming convention: `ADR-NNN-short-title.md`
2. Include all required sections in order:
   - **Title** — `ADR-NNN: Descriptive Title`
   - **Status** — `Proposed`, `Accepted`, `Deprecated`, or `Superseded`
   - **Date** — Date the decision was made
   - **Context** — What prompted this decision? What problem or question arose?
   - **Options Considered** — Each alternative evaluated, with pros and cons
   - **Decision** — The chosen option, stated clearly in one sentence
   - **Rationale** — Why this option was selected over the alternatives
   - **Consequences** — Positive, negative, and neutral outcomes of the decision
3. Add the new ADR to the index table in this README.
