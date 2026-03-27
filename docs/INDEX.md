# GENESIS DOCS INDEX
Last updated: 2026-03-21
Maintained by: Claude Chat (update after every session that creates/modifies docs)

---

## HOW TO USE THIS INDEX

**Rule for all agents and Claude Code:**
If a file is not in this index, it does not officially exist for governance purposes.
When you create or modify a governance file → update this index in the same session.

**STATUS values:**
- CANONICAL — the single source of truth for this topic. Use this file.
- SUPERSEDED — replaced by a newer file. Do not use for decisions.
- ARCHIVE — kept for history only. Do not reference in builds.
- TEMPLATE — blank template, not a decision document.
- LIVE — actively updated log or running document.

---

## CORE GOVERNANCE (read these first in any session)

| File | Topic | Status | Notes |
|------|-------|--------|-------|
| GENESIS_BOOK.md | CANONICAL — The living history. Three voices: Founder, Genesis, System. Sacred — never rewrite, only extend. | CANONICAL | Three-part structure + Appendix. Auto-append via chronicle with track routing. |
| GENESIS_PRINCIPLES.md | 9 locked principles + 3 ADRs | CANONICAL | Never modify without ADR |
| CONTRACTOR_STANDARDS.md | Contractor documentation + data contract + lifecycle rules | ARCHIVE | Archived 2026-03-19 → ~/AI/archive/contractors_pre_heart/ (D-012) |
| CONTRACTOR_OPERATING_MODEL.md | How pillar heads train, manage, and QC contractors — boot template, 3 checkpoints, quality lever | ARCHIVE | Archived 2026-03-19 → ~/AI/archive/contractors_pre_heart/ (D-012) |
| AI_ROLE_AUTHORITY.md | Role definitions for all contributors | CANONICAL | Updated 2026-03-15 |
| COPILOT_AUTONOMY.md | 4-layer operating model | CANONICAL | |
| OS_ARCHITECTURE.md (root) | Three-pillar architecture (AOS Core, Factory, Studio) + four-layer model | CANONICAL | v3.0, updated 2026-03-18 |
| S_TEAM_OPERATING_MODEL.md | S1-S6 pipeline operating model | CANONICAL | Updated 2026-03-15 |
| AGENT_CREATION_POLICY.md | Rules for creating new agents | CANONICAL | |

---

## GOVERNANCE — NEWER (supersede older architecture docs)

| File | Topic | Status | Notes |
|------|-------|--------|-------|
| GenesisVault/Architecture/governance/genesis_governance_model.md | Full governance model, 5 quality layers, stage gates | CANONICAL | Written 2026-03-15 |
| GenesisVault/Architecture/frameworks/genesis_quality_layers.md | All 5 quality layers in detail | CANONICAL | Written 2026-03-15 |
| GenesisVault/Architecture/frameworks/self_correction_layer.md | Genesis Reflector design | CANONICAL | Written 2026-03-15 |

---

## SESSION CONTROL (Claude Code reads these every session)

| File | Topic | Status | Notes |
|------|-------|--------|-------|
| ~/AI/CLAUDE.md | Claude Code standing instructions | CANONICAL | Updated 2026-03-22 |
| ~/AI/state/conversational_identity.md | How Genesis speaks on Channel and Telegram — voice, tone, relationship rules | CANONICAL | Migrated from GenesisVault 2026-03-22 |
| ~/AI/roadmap/future_builds.md | Future build queue — session-start read, propose when dependencies met | CANONICAL | Migrated from GenesisVault 2026-03-22 |
| ~/AI/bootstrap/session_bootstrap.md | Claude Chat session init | CANONICAL | Updated 2026-03-16 |
| ~/AI/core/session_state.py | Session state persistence — capture/restore/format_bootstrap | CANONICAL | Writes to state/session_state.json |
| ~/AI/state/session_state.json | Serialized session state (auto-generated) | LIVE | Written by session_state.py at session end |
| ~/AI/roadmap/session_report.md | Latest Claude Code build report | LIVE | Overwritten each session |
| ~/AI/roadmap/next_session.md | What happens next | LIVE | Claude Chat maintains |
| ~/AI/roadmap/review_instruction.md | Current build direction | LIVE | Claude Chat writes |

---

## MCP SERVER (added 2026-03-16)

| File | Topic | Status | Notes |
|------|-------|--------|-------|
| ~/AI/tools/genesis_mcp_server.py | MCP server exposing Genesis tools | CANONICAL | Port 7071, Streamable HTTP |
| ~/AI/tools/genesis.mcp.server.plist | LaunchAgent plist template | CANONICAL | cp to ~/Library/LaunchAgents/ |
| ~/AI/bootstrap/mcp_connection_guide.md | How to connect each Claude surface | CANONICAL | Claude.ai, Desktop, Code, Chrome |
| ~/AI/bootstrap/chrome_extension_bootstrap.md | Chrome extension API bridge guide | CANONICAL | Uses localhost:7070 not MCP |

---

## PLANNING

| File | Topic | Status | Notes |
|------|-------|--------|-------|
| docs/planning/GENESIS_BACKLOG.md | Active backlog | LIVE | Claude Chat writes only |
| ~/AI/ROADMAP.md | Phase roadmap | CANONICAL | |
| docs/planning/GENESIS_VISION.md | North Star and mission | CANONICAL | |

---

## QA AGENT

| File | Topic | Status | Notes |
|------|-------|--------|-------|
| ~/AI/tools/qa_agent.py | QA verification agent — checks specialist results + session reports | CANONICAL | Created 2026-03-16 |
| ~/AI/tools/qa_runner.sh | Shell wrapper for qa_agent.py (non-blocking) | CANONICAL | Created 2026-03-16 |
| ~/AI/config/qa_rules.json | Configurable QA check rules + severity levels | CANONICAL | Created 2026-03-16 |

---

## GENESIS STUDIO (consolidated 2026-03-18)

| File | Topic | Status | Notes |
|------|-------|--------|-------|
| ~/AI/studio/INDEX.md | Genesis Studio master index — single entry point | CANONICAL | Created 2026-03-18 |
| ~/AI/studio/STATE_OF_VX_RESEARCH.md | VX research synthesis — 43 files analyzed | CANONICAL | Created 2026-03-18, HIGH confidence on problem + market gap |
| ~/AI/studio/products/vx-personal/MVP_SPEC_DRAFT.md | VX Personal MVP spec — 8 features in, 11 out | CANONICAL | Created 2026-03-18, awaiting Founder decisions |
| ~/AI/studio/products/vx-personal/SPEC.md | VX Personal product spec | CANONICAL | Consolidated from vx-product/ |
| ~/AI/studio/products/vx-personal/EXECUTIVE_SUMMARY.md | VX strategy memo | CANONICAL | Consolidated from vx-product/ |
| ~/AI/studio/products/vx-personal/ARCHITECTURE.md | VX architecture spec | UNDER REVIEW | Consolidated from vx-product/ |
| ~/AI/studio/products/vx-business/BRIEF.md | VX Business concept | PLACEHOLDER | Created 2026-03-18 |
| ~/AI/studio/products/vx-enterprise/BRIEF.md | VX Enterprise concept | PLACEHOLDER | Created 2026-03-18 |
| ~/AI/studio/research/ | All research (market, user, product, startup, framework) | CANONICAL | 14 files consolidated |
| ~/AI/studio/discovery/ | Interview templates, surveys, feedback forms | CANONICAL | 7 files consolidated |
| ~/AI/studio/gtm/ | Product thesis, brief, identity, skills | CANONICAL | 4 files consolidated |
| ~/AI/studio/strategy/ | Strategic review, pivot, deliberation log | CANONICAL | 4 files consolidated |
| ~/AI/studio/ip/ | Patents, inventions, trade secrets, copyrights | CANONICAL | 4 files consolidated |
| ~/AI/studio/builds/ | Symlinks to all VX prototypes in vx-product/ | LIVE | 8 symlinks |
| ~/AI/studio/agents/product_agents.md | 4 product agents (discovery, strategy, definition, commercialization) | CANONICAL | Consolidated |
| ~/AI/studio/products/vx-personal/LEARNINGS.jsonl | VX product learnings — structured feedback from sessions | LIVE | Created 2026-03-18, 5 seed entries |
| ~/AI/studio/products/vx-personal/SPEC_LEARNING_LOOP.md | VX Product Learning Loop automation spec | CANONICAL | Created 2026-03-18, Founder directive |

**Note:** Original directories archived to `~/AI/archive/studio-consolidation-2026-03-18/`. Source directories still exist (not yet removed).

---

## GENESIS FACTORY — REVIEWER TOOL (created 2026-03-18)

| File | Topic | Status | Notes |
|------|-------|--------|-------|
| ~/AI/command_center/review_server.py | Reviewer Tool backend — FastAPI on :7200 | CANONICAL | Auto-discovers projects, serves previews, saves feedback, queues rebuilds |
| ~/AI/command_center/reviewer.html | Reviewer Tool UI — 3-column review interface | CANONICAL | Project list, live preview, section feedback, rebuild button, WebSocket reload |
| ~/AI/command_center/rebuild_watcher.py | Rebuild loop daemon — polls rebuild_queue/, invokes Claude CLI | CANONICAL | Created 2026-03-20, closes the rebuild loop (P0 fix) |
| ~/AI/command_center/start_reviewer.sh | One-command startup for Reviewer + rebuild watcher | CANONICAL | Created 2026-03-20, 127.0.0.1 only |
| ~/AI/command_center/REVIEWER_GUIDE.md | Reviewer Tool operating guide | CANONICAL | How to start, use, and understand the rebuild loop |
| ~/AI/docs/adr/ADR-005-reviewer-tool-architecture.md | Architecture decision: Reviewer Tool design + rebuild engine | CANONICAL | Founder-approved: Claude Code direct edits, port 7200, HTML-only v1 |
| ~/AI/tools/prototype_review.html | Original standalone review UI (single project) | CANONICAL | Still works with ?config= param, superseded by reviewer.html for multi-project use |
| ~/AI/tools/review_config_generator.py | Auto-generates review_config.json from S4 HTML | CANONICAL | |

---

## VX SESSION SCHEMA (created 2026-03-18)

| File | Topic | Status | Notes |
|------|-------|--------|-------|
| ~/AI/docs/SPEC_VX_SESSION_SCHEMA.md | VX session file JSON schema + session closed signal + brief plugin contract | CANONICAL | AOS Core owns schema, Factory builds brief plugin against it |

---

## VXM (VX Memory — Brain self-maintenance layer, created 2026-03-20)

| File | Topic | Status | Notes |
|------|-------|--------|-------|
| ~/AI/core/vxm_brief.py | VXM Session Brief + Genesis Activity Awareness | CANONICAL | Renamed from vx_brief.py |
| ~/AI/core/vxm_capture.py | VXM Capture — CLI + Telegram sessions | CANONICAL | Renamed from vx_capture.py |
| ~/AI/core/vxm_daemon.py | VXM Capture + Internalization Daemon | CANONICAL | Renamed from vx_daemon.py |
| ~/AI/brain/chain_watcher.py | Brain Chain Watcher — keeps multi-step chains moving overnight | CANONICAL | Created 2026-03-20 |

---

## CHRONICLE SYSTEM

| File | Topic | Status | Notes |
|------|-------|--------|-------|
| ~/AI/core/genesis_chronicle.py | Chronicle capture, digest, and book-append engine | CANONICAL | Feeds into GENESIS_BOOK.md on milestones |
| ~/AI/docs/chronicle/ | Daily digest output from chronicle capture system | LIVE | One .md per day |
| ~/AI/state/chronicle.jsonl | Raw chronicle journal (append-only) | LIVE | Source data for digests |

---

## MEMORY SYSTEM

| File | Topic | Status | Notes |
|------|-------|--------|-------|
| ~/AI/core/genesis_memory.py | Genesis Memory — SQLite + FTS5 long-term memory | CANONICAL | 312 entries |
| ~/AI/core/memory_recall.py | Proactive recall — briefings, task recall, digest, patterns | CANONICAL | Rewired to SQLite 2026-03-18 |
| ~/AI/memory/genesis_memory.db | Memory database (SQLite) | LIVE | Primary memory store |

---

## TASK LIFECYCLE (created 2026-03-22)

| File | Topic | Status | Notes |
|------|-------|--------|-------|
| ~/AI/state/tasks.json | Task lifecycle tracker — schema v1.0, tracks all dispatched tasks | CANONICAL | Created 2026-03-22 |
| ~/AI/state/results/ | Worker result files — evidence of task completion | CANONICAL | Workers write here, Genesis reads to verify |
| ~/AI/state/results/README.md | Results directory conventions | CANONICAL | Naming, workflow, rules |
| ~/AI/state/bootstrap/ | Session continuity files — open work carried across sessions | CANONICAL | bootstrap_YYYY-MM-DD.md format |
| ~/AI/state/bootstrap/README.md | Bootstrap directory conventions | CANONICAL | What goes in each file |
| ~/AI/state/bootstrap/bootstrap_2026-03-22.md | First bootstrap file — infrastructure build | LIVE | Created 2026-03-22 |

---

## VX PRODUCT (build repository — symlinked from studio/builds/)

| File | Topic | Status | Notes |
|------|-------|--------|-------|
| ~/AI/vx-product/ | VX build repository (Swift apps, extension, proxy, desktop) | LIVE | Symlinked from studio/builds/ |

---

## FOUNDER BOARD

| File | Topic | Status | Notes |
|------|-------|--------|-------|
| ~/AI/founder_board/*.json | Founder board stage storage (signals, ideas, experiments, active, holding) | LIVE | Created 2026-03-16 |

---

## SKILLS

| File | Topic | Status | Notes |
|------|-------|--------|-------|
| GenesisVault/Architecture/skills/genesis-build/SKILL.md | Claude Code build conventions | CANONICAL | Written 2026-03-16 |
| ~/.claude/skills/genesis-build/SKILL.md | Installed copy (auto-loads in Claude Code) | CANONICAL | Installed 2026-03-16 |

---

## REFERENCE (useful but not primary governance)

| File | Topic | Status | Notes |
|------|-------|--------|-------|
| GENESIS_MANIFESTO_V2.md | Philosophy, locked | CANONICAL | Sections 11-12 updatable |
| GENESIS_OS_BOUNDARY_POLICY.md | What requires founder approval | CANONICAL | |
| GENESIS_OUTBOUND_POLICY.md | Outbound action rules | CANONICAL | |
| AGENT_SPEC_TEMPLATE.md | Template for new agents | TEMPLATE | |
| .claude/experiment-template/ | Standard structure and write boundaries for isolated experiment worktrees | TEMPLATE | Created 2026-03-21 |
| SESSION_OUTPUT_FORMAT.md | Session report format | SUPERSEDED | Now in CLAUDE.md |
| OPERATOR_GUIDE.md | Founder operations guide | CANONICAL | |

---

## SUPERSEDED (do not use for decisions)

| File | Topic | Superseded by |
|------|-------|---------------|
| GENESIS_COMPLETE_DOCUMENTATION.md | Generated snapshot Mar 12 | OS_ARCHITECTURE.md + GENESIS_PRINCIPLES.md |
| GENESIS_FULL_CONTEXT.md | Context alignment Mar 14 | genesis_governance_model.md |
| GENESIS_ARCHITECTURE_MAP.md | Architecture map | OS_ARCHITECTURE.md |
| GENESIS_SYSTEM_MANUAL.md | System manual | OS_ARCHITECTURE.md + GENESIS_PRINCIPLES.md |
| GENESIS_IDENTITY.md | Identity anchor | GENESIS_PRINCIPLES.md + ADR-003 |
| NEW_SESSION_BOOTSTRAP.md | Old bootstrap | bootstrap/session_bootstrap.md |
| 2026-03-14_COO_Architecture.md | COO model | AI_ROLE_AUTHORITY.md |
| 2026-03-14_Approval_Gate_Governance.md | Gate governance | genesis_governance_model.md |
| 2026-03-14_Planner_Agent_Design_Spec.md | Planner spec | Current planner implementation |

---

## ARCHIVE (history only)

| File | Notes |
|------|-------|
| ~/AI/archive/genesis-pro_archived_2026-03-22/ | Genesis Pro workspace — retired 2026-03-22, consolidated into ad-hoc instance model |
| 2026-03-14_Session_Log_ClaudeCode.md | Historical session log |
| 2026-03-14_Post_Build_Next_Steps.md | Historical |
| 2026-03-14_Genesis_Roadmap_v1.md | Superseded by ROADMAP.md |
| GENESIS_FOUNDATION_RETROFIT.md | Historical retrofit plan |
| DAILY_SPEND_GUARD_PLAN.md | Implemented — see governance/cost_guard.py |
| HAIKU_BOUNDARY_POLICY.md | Historical |
| TELEGRAM_HAIKU_LAYER_DESIGN.md | Historical |
| MONITOR_ACTIVE_MODE.md | Historical |

---

## MAINTENANCE RULE

Every Claude Code session that creates or modifies a governance file
must update this INDEX in the same session_report.md.

Every weekly Genesis Reflector run checks:
- Files created since last update not in this index → flag
- Two docs with >60% semantic overlap → flag for merger
- SUPERSEDED files still being referenced → flag

Claude Chat reviews INDEX drift as part of every session review.
