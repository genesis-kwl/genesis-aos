# Genesis Capabilities — Founder Vision
# Authority: Founder directive 2026-03-27 02:45 ET
# This is not a task list. This is the product architecture.

---

## Priority Order (Founder-defined)

### 1. LEARN (highest priority)
Everything Genesis creates must learn. Not "save to memory" — real learning.
- Every interaction generates data
- Every data point feeds back into decisions
- Analytics on everything: user behavior, research quality, design effectiveness
- Genesis itself learns from every conversation, every build, every failure
- Products we build for clients must learn from their users
- This is the foundation under everything else

### 2. RESEARCH (the product)
McKinsey-level deep research. This is what people pay for.
- No assumptions. Facts only. Data-driven.
- Industry-standard methodology: primary sources, verified data, cross-referenced
- Deep research = competitive analysis, market sizing, pain point identification, trend analysis
- Output quality: something a Fortune 500 CEO would pay $50K for
- Platform vision: online website where people pay for deep insights
- Everything Genesis builds starts with research — real problems, real pain points
- If we don't understand the problem deeply, we don't build the solution

### 3. DESIGN (the attraction)
World-class UX that solves real problems and generates revenue.
- Not decoration — problem-solving through design
- Top of the line: Apple-level attention to detail
- Intuitive: zero learning curve
- Revenue-generating: design that converts, retains, grows
- Brand-building: puts Genesis on the map
- Every pixel has purpose

### 4. BACKEND (the foundation)
Must work. Period.
- Zero bugs
- Zero lag
- Zero breaking
- Production-grade from day one
- If it ships, it works

### 5. DISTRIBUTION / BUSINESS / LEGAL
How Genesis reaches the world.
- Business model design
- Legal structure
- Go-to-market strategy
- Partnerships
- Compliance

---

## What this means for Genesis architecture

### "Worker가 하면 된다" is WRONG for capabilities.

A Claude CLI worker doing a web search is NOT McKinsey-level research.
A Claude CLI worker writing HTML is NOT Apple-level design.

Capabilities need:
- **Methodology** — structured process, not ad-hoc prompts
- **Quality gates** — output must meet a standard before it ships
- **Learning loops** — every output feeds back into improving the next one
- **Data layer** — analytics on what worked, what didn't, why

### What needs to be built (architecture, not just code):

**Learn System:**
- Event tracking on every Genesis action
- Analytics pipeline (what's working, what's failing)
- Feedback loops (output quality → prompt improvement)
- Pattern detection across conversations, builds, research
- This is NOT just /api/learn extracting keywords. This is a data platform.

**Research Engine:**
- Multi-source methodology (web, databases, APIs, documents)
- Verification layer (cross-reference claims, check sources)
- Structured output (consistent format, reliable quality)
- Research memory (past research informs future research)
- Quality scoring (how good was this research? what was missing?)

**Design System:**
- Research-driven design (every design decision backed by data)
- Component library (reusable, tested, accessible)
- Brand system (consistent across all Genesis outputs)
- UX methodology (user research → wireframe → prototype → test → iterate)
- Quality review process

**Backend Standard:**
- Test coverage requirement
- Performance benchmarks
- Error handling everywhere
- Monitoring and alerting
- Zero-downtime deployments

**Distribution:**
- Platform architecture (web app for research product)
- Payment integration
- Legal framework
- Marketing/growth engine

---

## Current state vs. target

| Capability | Current | Target |
|---|---|---|
| Learn | Keyword extraction from chat | Full analytics + feedback loops |
| Research | Claude CLI web search | Structured methodology + verification + quality scoring |
| Design | Empty scaffold | Research-driven design system + component library |
| Backend | 8200 works but fragile | Production-grade, tested, monitored |
| Distribution | Nothing | Platform + payments + legal |

---

## Next steps (CC1 recommendation)

This is too big to build overnight. This needs:
1. Deep research on how McKinsey/BCG/Bain actually do research (use Genesis to research research)
2. Architecture design for the Learn system (data model, event schema, analytics pipeline)
3. Research engine prototype (one vertical, one use case, prove the quality)
4. Design system foundation (typography, colors, components, brand)

The overnight standing goals (awareness update, memory cleanup) are correct — 
that's Intelligence maintaining itself. Capabilities is a different conversation.

---

Version: 1.0
Date: 2026-03-27
