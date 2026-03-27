# ADR-004 — Autonomous Operating Model

**Date:** 2026-03-17
**Status:** ACCEPTED
**Decided by:** Founder (Kyuwon Lee)

---

## Context

Genesis Core AOS has three active components: Brain (Haiku), Mind (DeepSeek V3), and Hand (Claude Opus). As of 2026-03-17, all three are wired and communicating through the Brain's routing layer (localhost:7100).

The question: how should these components operate day-to-day? Should every decision flow through the founder, or can the system operate autonomously within defined boundaries?

## Decision

Genesis will move toward an autonomous operating model with defined authority boundaries.

### Operating Tiers

**Tier 1 — Autonomous (90% of work)**
Each component acts independently within its authority. No founder approval needed. No council. Fast.

**Tier 2 — Escalation (9% of work)**
A component encounters something outside its authority. It escalates to the Brain. Brain decides or escalates to the Founder.

**Tier 3 — Council (1% of work)**
A decision is significant enough that all perspectives matter. Brain, Mind, and Hand convene. Each contributes. Brain synthesizes a recommendation. Founder decides.

### Authority Boundaries (to be defined)

Brain:
- CAN: route tasks, log events, check status, manage receipts, classify intent
- CAN: reject tasks that violate governance principles
- CANNOT: approve spending, change architecture, modify principles
- ESCALATES: ambiguous intent, conflicting priorities, governance questions

Mind:
- CAN: answer founder questions, summarize status, dispatch to Hand via Brain
- CAN: make operational suggestions
- CANNOT: commit to deliverables, change timelines, approve spending
- ESCALATES: strategic decisions, resource allocation, anything with external impact

Hand:
- CAN: design implementation, write code, create files, run tests, build apps
- CAN: choose architecture and file structure within a task
- CANNOT: start new projects, delete production code, push to remote, contact externals
- ESCALATES: tasks that conflict with existing architecture, unclear requirements

### Council Triggers

The council convenes when:
- Architecture is being changed
- A new product or project is proposed
- Strategy is being shifted
- Governance principles are being reconsidered
- Any component disagrees with the Brain's routing decision

### Founder's Role

The Founder is the CEO. Not in the daily loop, but:
- Sets the boundaries (this document)
- Reviews council recommendations
- Has override authority on everything
- Approves Tier 3 decisions

## Consequences

- The system can operate without the Founder being present for most work
- Clear accountability: each component knows what it can and cannot do
- Escalation path prevents unauthorized actions
- Council prevents tunnel vision on big decisions
- The Founder's time is spent on strategy, not operations

## Next Steps

1. Implement authority boundaries in Brain's routing logic
2. Build the `/council` endpoint
3. Define escalation rules in governance config
4. Test autonomous operation with a real task cycle
