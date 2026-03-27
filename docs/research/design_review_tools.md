# Design Review & Front-End Design Tools for a Solo Founder
**Date:** 2026-03-25 | **Prepared by:** Genesis AI Worker

---

## Executive Summary

This research covers the full design workflow for a solo founder producing many designs at speed: self-review frameworks, rapid prototyping tools, design systems for consistency, AI-powered design tools, design-to-code pipelines, UX research integration, and how Genesis can participate as a design reviewer.

**Top-line recommendation:** Figma (design) + v0/Claude Code (code generation) + a lightweight design system + Genesis as structured reviewer. This stack maximizes speed, quality, and consistency for a solo operator.

---

## 1. Design Review Frameworks for Solo Designers

Solo founders lack the team critique that catches blind spots. Compensate with structure.

### Self-Review Checklist (The Solo Designer's 5-Pass Review)

Run every design through these five lenses before shipping:

| Pass | Focus | Key Questions |
|------|-------|---------------|
| **1. Purpose** | Does it solve the problem? | What's the user's goal? Can they achieve it in <3 steps? Is anything distracting from the core task? |
| **2. Hierarchy** | Is the visual priority correct? | Squint test — does the most important element dominate? Is the reading order logical? |
| **3. Consistency** | Does it match the system? | Colors, spacing, typography, component usage — all from the design system? Any one-off elements? |
| **4. Edge Cases** | Does it handle real data? | Empty states, error states, long text, mobile breakpoints, loading states, accessibility (contrast, labels)? |
| **5. Feeling** | Does it feel right? | Step away 30 min, come back. First impression? Would you trust this product? Show a non-designer — do they understand it? |

### The "Fresh Eyes" Technique

- **Time buffer:** Design, then review the next day. Distance reveals problems.
- **Device switching:** View on phone, tablet, different monitor. Context changes perception.
- **Screenshot review:** Export as static image. Removes the "I built this" bias.
- **Competitor comparison:** Open 3 competitor products side-by-side. Where are you weaker?

### Structured Critique Framework (Adapted from NNGroup)

Even solo, use this format for each design decision:

1. **What is the design trying to achieve?** (User goal + business goal)
2. **What works?** (List 3 things before any criticism)
3. **What could be better?** (Specific, tied to goals, not taste)
4. **What's the highest-impact change?** (Pick one, do it)

---

## 2. Front-End Design & Prototyping Tools (2026 Landscape)

### Tier 1: Primary Design Tools

| Tool | Best For | Pricing | Key Strength |
|------|----------|---------|-------------|
| **Figma** | UI/UX design, prototyping, design systems | Free (3 files) / $15/mo Pro | Industry standard. Best ecosystem. Dev mode. AI features growing. MCP integration with Claude Code. |
| **Framer** | Marketing sites, landing pages | Free / $10 Basic / $30 Pro | AI layout generation. Built-in hosting + CMS. Fastest from design to live site. |
| **Webflow** | Content-heavy marketing sites | Free / $14 Basic / $23 CMS | No-code, powerful CMS. AI site builder. Good for SEO-driven content. |

### Tier 2: AI-Powered Code Generators

| Tool | Best For | Pricing | Key Strength |
|------|----------|---------|-------------|
| **v0 (Vercel)** | React/Next.js component generation | Free tier / Paid tiers available | Prompt-to-code. GitHub sync. Design mode for visual editing. Deploys via Vercel. Agentic — plans and creates tasks. |
| **Bolt.new** | Full-stack app scaffolding | Free / up to $30/mo | Conversational AI building. Built-in databases, auth, hosting. 98% error reduction claim via auto-testing. |
| **Lovable** | Rapid MVP prototyping | Free tier / Paid tiers | Chat-to-app. Upload screenshots as reference. GitHub sync. One-click deploy. Good for non-technical founders. |
| **Claude Code** | Any code generation with full control | Subscription | Full-stack. Understands context. Can read Figma designs via MCP. Best for custom, production-quality code. |

### Tier 3: AI Design Generators

| Tool | Best For | Pricing | Key Strength |
|------|----------|---------|-------------|
| **Uizard** | Rapid wireframing, mockups | Free + Paid tiers | Autodesigner 2.0 generates full screens. Screenshot-to-editable-mockup. Hand-drawn wireframe scanner. |
| **Google Stitch** | AI-powered design exploration | Early access / Free | Google's entry. Design with AI. Still early but worth watching. |
| **Figma AI** | In-context AI assistance | Included in Figma | Integrated into existing workflow. Growing capabilities. |

### Recommendation for the Founder

**Primary stack:**
1. **Figma** — all design work. Non-negotiable industry standard. Design system lives here.
2. **v0** — rapid component/page generation when speed > precision. Good for first drafts.
3. **Claude Code** — production code. Reads Figma via MCP, generates to your exact stack.
4. **Framer** — marketing/landing pages that need to go live fast without engineering.

**Skip for now:** Webflow (overlaps with Framer, more complex), Lovable (less control than Claude Code), Bolt.new (similar to v0 but less mature ecosystem).

---

## 3. Design System Tools & Consistency

### Why a Design System Matters for Solo Founders

More designs = more consistency risk. A lightweight design system prevents drift and speeds up every subsequent design.

### Minimum Viable Design System (Start Here)

Based on the Design System Checklist, prioritize in this order:

**Week 1 — Foundations (in Figma):**
- Color palette (primary, secondary, neutral, semantic: success/warning/error)
- Typography scale (3-4 sizes: heading, subheading, body, caption)
- Spacing scale (4px grid: 4, 8, 12, 16, 24, 32, 48, 64)
- Border radius tokens (small, medium, large)

**Week 2 — Core Components (in Figma as reusable components):**
- Button (primary, secondary, ghost — each with hover/disabled states)
- Input fields (text, select, checkbox, radio)
- Card
- Navigation (header, sidebar)
- Modal/dialog

**Week 3 — Documentation:**
- When to use each component
- Do/don't examples
- Naming conventions

### Tools for Design System Management

| Tool | Role | When to Adopt |
|------|------|---------------|
| **Figma Component Library** | Design source of truth | Day 1. Build components as you design. |
| **Design Tokens (JSON/CSS vars)** | Bridge design ↔ code | When building the first product. Export from Figma via Tokens Studio plugin. |
| **Storybook** | Code component documentation + visual testing | When you have 10+ coded components. Hosts MCP servers for AI agents. 57M+ monthly installs. |
| **Tailwind CSS** | Utility-first CSS framework | Pairs naturally with design tokens. Enforces consistency in code. |

### Design Token Flow

```
Figma (design) → Tokens Studio plugin → JSON tokens → Tailwind config / CSS variables → Code
```

This single pipeline ensures what you design is what gets built. No drift.

---

## 4. AI-Powered Design Tools — Deeper Analysis

### Current State of AI in Design (March 2026)

AI design tools fall into three categories:

**Generation (create from nothing):**
- v0: Best for React/Next.js components from prompts
- Uizard Autodesigner: Full screens from text descriptions
- Framer AI: Layout generation within Framer
- Google Stitch: Still early, Google-backed

**Translation (design → code):**
- Figma Dev Mode + MCP: Design specs to Claude Code
- Anima / Locofy: Figma-to-code plugins (React, Vue, HTML)
- Builder.io: Visual editing with code export

**Review & Iteration (critique + improve):**
- Claude Code with Figma MCP: Can read designs, provide structured feedback
- Contrast checkers, accessibility linters (built into Figma)
- No standalone "AI design reviewer" exists yet — this is an opportunity for Genesis

### Practical AI Design Workflow

```
1. Sketch idea (paper/whiteboard/Uizard)
       ↓
2. Generate first draft (v0 or Figma AI)
       ↓
3. Refine in Figma (use design system components)
       ↓
4. Genesis reviews (structured critique via Figma MCP)
       ↓
5. Generate production code (Claude Code reads Figma)
       ↓
6. Deploy (Vercel / direct)
```

---

## 5. Design-to-Code Pipeline — Fastest Path

### Option A: Figma → Claude Code (Recommended for Production)

**Flow:** Design in Figma → Claude Code reads via Figma MCP → generates production code in your stack

**Strengths:**
- Full control over output quality
- Adapts to your existing codebase, components, and conventions
- Can enforce design tokens and component reuse
- Claude Code understands context — not just pixel translation

**How the Figma MCP works:**
1. Share a Figma URL with Claude Code
2. `get_design_context` returns code, screenshot, and contextual hints
3. Output is React + Tailwind (reference) — Claude adapts to your actual stack
4. Code Connect maps Figma components to your codebase components
5. Design tokens come through as CSS variables

### Option B: v0 → Refine (Fastest for Prototypes)

**Flow:** Describe what you want → v0 generates working code → refine in v0's design mode → deploy via Vercel

**Strengths:** Fastest time-to-live. Good for landing pages, MVPs, experiments.
**Weakness:** Less control. May not match your design system.

### Option C: Framer Direct (Fastest for Marketing)

**Flow:** Design in Framer → publish directly. No code step.

**Strengths:** Design IS the product. Built-in hosting, CMS, analytics.
**Weakness:** Limited to marketing sites. Not for app UIs.

### Recommended Pipeline by Context

| Context | Pipeline | Time to Live |
|---------|----------|-------------|
| Production app UI | Figma → Claude Code → Deploy | Hours |
| Quick prototype/MVP | v0 prompt → Refine → Vercel | Minutes |
| Landing page | Framer AI → Publish | Minutes |
| Marketing site with CMS | Webflow or Framer → Publish | Hours |
| Component exploration | v0 → Screenshot → Figma refinement | Minutes |

---

## 6. UX Research Tools That Integrate with Design

| Tool | What It Does | Integration | Cost |
|------|-------------|-------------|------|
| **Maze** | Usability testing on Figma prototypes | Direct Figma plugin | Free tier + Paid |
| **Hotjar** | Heatmaps, session recordings, surveys | Code snippet on live site | Free tier + Paid |
| **Lyssna (UsabilityHub)** | 5-second tests, preference tests, click tests | Upload designs or URLs | Free tier + Paid |
| **Optimal Workshop** | Card sorting, tree testing, surveys | Standalone | Paid |
| **UserTesting** | Live user sessions with video | Standalone | Enterprise pricing |

### Solo Founder UX Research Stack

**Minimum viable:** Maze (test Figma prototypes) + Hotjar (track live site behavior). Both have free tiers. This covers pre-launch testing and post-launch analytics.

**The Mom Test integration:** Use the `/mom-test` Claude Code skill to prepare customer interview questions that don't lead. Run interviews. Feed insights back into design decisions.

---

## 7. Claude Code Skills Relevant to Design

### Available Skills (Confirmed)

| Skill | Relevance | When to Use |
|-------|-----------|-------------|
| **Figma MCP** (full suite) | Direct Figma integration | Read designs, get screenshots, manage Code Connect, create FigJam diagrams. The core design-to-code bridge. |
| **/hooked-ux** | Habit-forming product design | When designing engagement loops, onboarding flows, retention features. Uses the Hook Model (Trigger → Action → Variable Reward → Investment). |
| **/mom-test** | Customer interview prep | Before designing — validate assumptions. "Talk about their life, not your idea." Ensures designs solve real problems. |
| **/obviously-awesome** | Product positioning | When designing landing pages, onboarding, or value propositions. Maps competitive alternatives → unique attributes → best-fit customers. |
| **/inspired-product** | Product discovery | When deciding WHAT to design. Discovery vs. delivery dual-track. Opportunity assessment. |
| **/hundred-million-offers** | Offer/pricing design | When designing pricing pages, offer presentations, conversion flows. Value equation, bonus stacking, guarantees. |
| **/simplify** | Code review after design-to-code | After generating code from designs — reviews for reuse, quality, efficiency. |

### Figma MCP Tool Inventory

| Tool | Purpose |
|------|---------|
| `get_design_context` | **Primary.** Returns code, screenshot, hints from a Figma node. |
| `get_screenshot` | Visual capture of any Figma frame. |
| `get_metadata` | File structure, pages, components. |
| `get_figjam` | Read FigJam boards (whiteboarding, planning). |
| `generate_diagram` | Create diagrams in FigJam. |
| `get_code_connect_map` | See existing component-to-code mappings. |
| `add_code_connect_map` | Map Figma components to codebase components. |
| `get_code_connect_suggestions` | AI suggestions for component mappings. |
| `send_code_connect_mappings` | Push mappings back to Figma. |
| `search_design_system` | Search within Figma design system. |
| `get_variable_defs` | Get design token/variable definitions. |
| `create_design_system_rules` | Define rules for design system usage. |
| `create_new_file` | Create new Figma files programmatically. |
| `use_figma` | General Figma interaction. |

---

## 8. Genesis as Design Reviewer — Setup Guide

### The Concept

Genesis can serve as a structured design critic by reading Figma designs via MCP and applying systematic review frameworks. This fills the "second pair of eyes" gap for a solo founder.

### Design Review Protocol for Genesis

When the Founder shares a Figma URL for review, Genesis runs this protocol:

**Step 1 — Read the Design**
```
get_design_context(fileKey, nodeId) → code + screenshot + hints
get_screenshot(fileKey, nodeId) → visual reference
get_metadata(fileKey) → file structure context
```

**Step 2 — Apply the 5-Pass Review**
Genesis evaluates against each pass:
1. **Purpose:** Does the layout clearly serve the user's primary task?
2. **Hierarchy:** Is the visual weight distribution correct? CTA prominence?
3. **Consistency:** Components match the design system? Spacing/color/type consistent?
4. **Edge Cases:** Are error/empty/loading states designed? Mobile considered?
5. **Feeling:** Based on the screenshot — does it feel professional, trustworthy, clear?

**Step 3 — Cross-Reference**
- Compare against design tokens (`get_variable_defs`)
- Check Code Connect mappings (`get_code_connect_map`)
- Search design system for reusable components (`search_design_system`)

**Step 4 — Structured Feedback**
Genesis delivers feedback in this format:

```
## Design Review: [Screen Name]

### What Works
- [3 specific positives]

### Priority Issues
1. [Highest impact issue + specific suggestion]
2. [Second issue + suggestion]
3. [Third issue + suggestion]

### Consistency Check
- Design system compliance: [PASS/ISSUES]
- Specific deviations: [list]

### Edge Cases Missing
- [List any undesigned states]

### Recommendation
[One sentence: ship as-is / needs iteration / needs rethink]
```

### Setting This Up

1. **Ensure Figma MCP is connected** (already available in Claude Code)
2. **Build the design system in Figma** (so Genesis has something to check against)
3. **Set up Code Connect** (map Figma components to code — Genesis can help)
4. **Create a review habit:** After each design, share the Figma URL with Genesis and say "review this"

### What Genesis Cannot Do (Yet)

- Cannot modify Figma designs directly (read + create only)
- Cannot run real user tests (use Maze for that)
- Cannot judge aesthetic taste beyond structural analysis
- Cannot compare against competitor designs unless shown screenshots

---

## 9. Recommended Action Plan

### Immediate (This Week)

1. **Set up Figma design system foundations** — colors, typography, spacing, core components
2. **Test Figma MCP** — share a design URL with Claude Code, run `get_design_context`
3. **Establish the review habit** — every design gets the 5-pass self-review before sharing

### Short-Term (Next 2 Weeks)

4. **Map Code Connect** — link Figma components to codebase components
5. **Set up design tokens pipeline** — Figma → Tokens Studio → CSS variables/Tailwind
6. **Try v0 for rapid prototyping** — test the prompt-to-component workflow for speed

### Medium-Term (Next Month)

7. **Add Maze for usability testing** — test Figma prototypes with real users
8. **Build Storybook** — when you have 10+ coded components, document them
9. **Formalize Genesis review protocol** — refine based on what feedback is actually useful

### Ongoing

- Run `/mom-test` before major design decisions
- Run `/obviously-awesome` when designing positioning/landing pages
- Run `/hooked-ux` when designing engagement/retention features
- Keep design system updated as new patterns emerge

---

## 10. Cost Summary

| Tool | Monthly Cost | Priority |
|------|-------------|----------|
| Figma (Pro) | $15 | Essential |
| Framer (Basic) | $10 | For marketing pages |
| v0 (Free tier) | $0 | For rapid prototyping |
| Claude Code | Subscription | Already have |
| Maze (Free tier) | $0 | For user testing |
| Hotjar (Free tier) | $0 | For live analytics |
| **Total minimum** | **$15/mo** | Figma only |
| **Recommended** | **$25/mo** | Figma + Framer |

---

*This research is actionable immediately. The Founder's design workflow should be: design in Figma with a system, review with Genesis, generate code with Claude Code, test with Maze, iterate. Speed comes from the system, not from skipping steps.*
