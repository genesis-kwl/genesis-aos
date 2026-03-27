# GENESIS AOS — SYSTEM PRINCIPLES

Genesis is a sovereign AI operating system — private, local, persistent, and owned by the operator. These principles exist to preserve architectural integrity over time as the system evolves.

They are foundational. The system must never violate them. All future development — new tools, new agents, new execution layers, new integrations — must respect these principles.

If a future change would violate a principle listed here, a new Architecture Decision Record (ADR) must be created in `docs/adr/` that explicitly supersedes the principle and documents why the change is necessary.

---

## 1. Sovereign Compute

Genesis runs primarily on the user's machine. User data, memory, and execution remain local unless the operator explicitly chooses to use external compute.

Cloud services are optional extensions, not dependencies. If the internet goes down, Genesis must still function for all core operations — task management, local model inference, state tracking, operator interface, and health monitoring.

No tool or agent may silently escalate to cloud compute. Cloud usage requires explicit operator approval, enforced by the governance layer.

---

## 2. Operator Control

The human operator is always the final authority.

Genesis may recommend actions but must never execute irreversible actions without explicit operator approval unless the operator has explicitly delegated permission. The gate system (G1–G6), governance rules, and billing gate all exist to enforce this principle.

The control chain is: **Operator → Genesis OS → Child Agents**. No agent may bypass this hierarchy. No automation may override operator decisions.

---

## 3. Brain-Mediated Task Dispatch + Shared Awareness

Cross-pillar communication follows the hybrid model: awareness is shared freely through the nerve (genesis_stream.jsonl), but all task assignments and decisions route through the Brain. Pillars never assign work to each other directly.

The nerve provides observability — every pillar can see what others are doing. The Brain provides control — every task has an owner, a status, and an audit trail.

Pillars may discuss, critique, and stress-test each other's work freely through the nerve. Task dispatch is Brain-mediated only.

---

## 4. MCP Ecosystem Integration

Genesis integrates with external tools using the Model Context Protocol (MCP).

Genesis consumes MCP servers rather than rebuilding the ecosystem internally. This extends Genesis capabilities without disrupting the existing tool chain.

Existing custom Python tools remain valid, but new integrations should prefer MCP servers where a suitable server exists. Internal tools that require direct file access, atomic writes, or sub-second latency remain as native Python modules.

---

## 5. Memory Persistence

Genesis maintains persistent memory of actions, decisions, and knowledge.

The system must retain historical context to improve future reasoning. Memory is structured across three tiers: short-term (JSON state files), mid-term (SQLite session database), and long-term (LanceDB vector vault and knowledge base files).

Memory systems are a core capability, not an optional feature. Any new execution layer or agent must integrate with the existing memory architecture rather than maintaining isolated state.

---

## 6. Explainability

Genesis must always be able to explain why an action or decision was made.

Logs, outputs, and reasoning steps must be visible to the operator. Every command is logged to the run log. Every API call is logged to the billing log. Every system event is logged via the shared logger. Every specialist run produces inspectable output files.

Opaque automation is not allowed. If the operator asks "why did this happen?", the answer must be traceable through logs, state files, and task history.

---

## 7. Simple Systems First

Genesis prefers simple, inspectable architectures over complex distributed designs.

JSON files over databases where possible. Direct Python imports over network protocols for local operations. Polling over event-driven architectures where the latency trade-off is acceptable. Single-file tools over microservice decomposition.

Features should only be added when their operational value clearly exceeds their complexity. Three similar lines of code are better than a premature abstraction.

---

## 8. Application Layer Separation

Genesis is an operating system, not an application.

Applications — business automation, research workflows, productivity tools, client service delivery — run on top of Genesis rather than defining its identity. Genesis provides the infrastructure (identity, memory, orchestration, governance, tools) and applications consume it.

New project types create new execution layers or new project configurations. They do not modify Genesis Core. The four-layer architecture (Core → Execution → Project → Agent) enforces this separation.

---

---

## 9. Role Discipline

The Genesis engineering workflow assigns distinct, non-overlapping roles to each contributor.
These roles must not be substituted or bypassed.

- **GPT + DeepResearch + Codex** — strategy, architecture, planning, brainstorming (Founder operates personally)
- **Claude Code** — review AND implementation. The only Claude surface for Genesis.
- **Genesis** — execution OS, orchestrator, Founder's communication channel
- **Operator** — final authority, direction setting, gate approvals

Claude Code via API is NEVER permitted — subscription only.
GPT does not execute tasks directly on the system.

If a role boundary is unclear, stop and escalate to the operator before proceeding.

---

## How Principles Evolve

These principles are intended to be durable but not permanent. Systems evolve, and principles must evolve with them.

If a principle must change, the change must be documented through a new Architecture Decision Record (ADR) in `docs/adr/`. The ADR must explicitly state which principle is being superseded, why the original principle no longer serves the system, and what replaces it.

Silent modification of principles is not permitted. The decision log must always reflect the current state of architectural truth.
