# ADR-003: Sovereign AI Operating System Identity

**Status:** Accepted
**Date:** 2026-03-11
**Deciders:** Kyuwon (Operator), GPT (Architect)
**Implemented by:** Claude Code

---

## Context

Genesis has evolved through multiple phases — from a prototype orchestration script (`genesis_core_20260307.py` with Ollama-based sovereign loop) to a full agentic operating system with 60+ tools, 7 active launchd services, a Telegram operator interface, a Streamlit dashboard, and a 4-specialist waterfall pipeline.

As Genesis grows, a foundational question must be answered: **What is Genesis?** The answer determines every architectural decision — what it can and cannot do, how agents relate to it, where boundaries are drawn, and how it presents itself.

Multiple identity models were considered.

## Options Considered

### Option A: AI Assistant

- Genesis is an assistant that helps the operator with tasks.
- **Problem:** Assistants are stateless, reactive, and disposable. Genesis is persistent (launchd services run 24/7), proactive (morning briefings, gmail watching, health monitoring), and owns state (task queue, execution state, memory vault, knowledge base). Calling it an "assistant" undersells the architecture and invites design decisions that treat it as ephemeral.

### Option B: AI Agent

- Genesis is an advanced AI agent.
- **Problem:** Agents are workers — they receive goals and execute tasks. Genesis does this, but it also creates agents, governs them, terminates them, manages their memory, and enforces permissions. An agent cannot govern other agents of the same class. The `GENESIS_OS_BOUNDARY_POLICY.md` explicitly states: "Genesis is not a project agent and not a worker role."

### Option C: AI Platform / Framework

- Genesis is a platform on which AI agents run.
- **Problem:** Platforms are passive infrastructure — they provide capabilities but don't act autonomously. Genesis actively polls task queues, sends briefings, watches Gmail, monitors health, and makes routing decisions. It's not just infrastructure; it has agency.

### Option D: Sovereign AI Operating System

- Genesis is a sovereign, private, local-first AI operating system owned by the operator.
- It provides: identity, memory, orchestration, routing, approvals, tools, logs, state, registry, and governance.
- Applications (client projects, specialist pipelines, agent workflows) are built on top of it.
- The operator is the sole authority. Genesis enforces the operator's governance rules.
- **Sovereign** = self-governing, not dependent on external cloud services by default.
- **Private** = runs on the operator's hardware, data stays local.
- **Local-first** = Ollama models as default runtime, cloud only with explicit approval.
- **Persistent** = launchd services, durable state files, long-term memory vault.
- **Owned** = the operator owns the system, its data, and its decisions.

## Decision

**Genesis is defined as a Sovereign AI Operating System — private, local, persistent, and owned by the user. Applications are built on top of it.**

## Rationale

1. **Architectural accuracy.** Genesis exhibits all characteristics of an operating system:
   - **Process management:** `agent_daemon.py` spawns and manages specialist processes, `runtime_state.py` tracks PIDs, `/stop` kills all subprocesses.
   - **File system:** Structured directories for tools, projects, knowledge, logs, state, config.
   - **Memory management:** Short-term (JSON state files), mid-term (SQLite session DB), long-term (LanceDB vector vault).
   - **Scheduling:** `task_queue.py` priority scheduling, `morning_briefing.py` cron-style execution, `gmail_watcher.py` interval polling.
   - **Security:** `governance.json` permission model, `billing_gate.py` resource gating, `GENESIS_OS_BOUNDARY_POLICY.md` access control.
   - **User interface:** Telegram bot (CLI equivalent), Streamlit dashboard (GUI equivalent), API bridge (programmatic access).
   - **Identity:** `identity_anchor.md` and `genesis.yaml` define who the system is, persisted across all contexts.

2. **Sovereignty as a design constraint.** Defining Genesis as sovereign creates clear architectural rules:
   - Local models are the default runtime — cloud is the exception, not the norm.
   - No silent cloud escalation (`governance.json`: `cloud_model_requires_approval: true`).
   - No external dependency for core operations — if the internet goes down, Genesis still runs.
   - Data stays on the operator's hardware unless explicitly sent outward.
   - The operator's governance rules are the highest authority — Genesis enforces them, it doesn't override them.

3. **Boundary clarity.** The OS identity creates a clean hierarchy:
   - **Genesis AOS** = Layer 1 (permanent core — identity, governance, orchestration).
   - **Execution modules** = Layer 2 (runtime — agent daemon, specialist runner, loops).
   - **Projects** = Layer 3 (client workspaces — Tom's Tours, Mia Min).
   - **Agents** = Layer 4 (specialist workers — S1, S2, S3, S4).

   Agents cannot modify the OS. Projects cannot access other projects. Execution modules operate within governance constraints. This layering is only coherent if Genesis is the OS, not one of the agents.

4. **Identity continuity.** The canonical self-introduction is:
   > "I'm Genesis — Kyuwon's local-first advanced AI operating system running on this Mac Mini. What do you need?"

   This has been stable since the Foundation Retrofit. It anchors all interactions — whether through Telegram, the dashboard, or Claude Code sessions. Changing the identity model would require updating every context injection, every specialist prompt's identity anchor, and every documentation reference.

5. **Future applications are built on top.** Current applications:
   - Service agency pipeline (S1→S4 specialist waterfall for client projects).
   - Operator conversation agent (multi-mode AI layer via Telegram).
   - Health monitoring and morning briefings.

   Future applications (booking agents, research agents, autonomous development agents) will be built on top of Genesis, not alongside it. The OS identity makes this layering natural — new applications register with the OS, use its tools, and operate within its governance.

## Consequences

### Positive

- Every new feature, tool, or agent has a clear integration point: register with the OS, use its APIs, respect its governance.
- The sovereignty constraint prevents architectural drift toward cloud dependency — every cloud call must be justified and approved.
- The OS boundary policy provides a durable security model — child agents cannot escalate privileges, access sibling projects, or modify core identity.
- Documentation, onboarding, and architecture discussions have a stable anchor: "Genesis is the OS, everything else runs on it."

### Negative

- The OS metaphor may be confusing to contributors expecting a simpler agent or chatbot model. Clear documentation (this ADR, the System Manual, the Architecture Map) mitigates this.
- Sovereignty implies self-sufficiency, but Genesis still depends on external APIs (Anthropic for Claude, Google for Gmail, Telegram for operator interface). "Sovereign" means governance control, not isolation — Genesis decides when and how to use external services.

### Neutral

- The identity is already implemented and running. This ADR documents an existing decision, not a new one.
- The 4-layer architecture (`genesis.yaml` lines 4-8) is the canonical expression of this identity in configuration.
