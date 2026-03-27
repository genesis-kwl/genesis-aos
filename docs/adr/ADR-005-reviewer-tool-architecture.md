# ADR-005: Reviewer Tool Architecture

**Date:** 2026-03-18
**Status:** Accepted
**Deciders:** Kyuwon Lee (Founder), Genesis (Instance 2)

## Context

Genesis Factory builds prototypes (HTML landing pages, app mockups) through a 4-specialist pipeline (S1-S4). The Founder needs to review these prototypes, leave section-level feedback, and see changes applied in real-time — without manually coordinating rebuild cycles.

Existing infrastructure:
- `prototype_review.html` — split-panel UI for section feedback (working, but no rebuild loop)
- `review_config_generator.py` — auto-generates section configs from HTML
- `reviewer.py` — delivery gate with Haiku summaries
- `review_feedback.json` / `review_config.json` — proven JSON schema for feedback
- `approvals.json` — pending/approved delivery tracking
- `roles/reviewer.md` — S5 reviewer role spec (pass/revise/reject, max 2 cycles)

**The gap:** The existing tool lets the Founder look and comment, but not change and see the result. Feedback goes into JSON, then Genesis Hand manually reads it, rebuilds, and re-serves. No loop.

## Decision

Build a **Reviewer Tool** — a central web interface where the Founder can:
1. See all reviewable projects in one place
2. Open any prototype in live preview (iframe)
3. Leave section-level feedback
4. Trigger a rebuild from feedback
5. See the updated result immediately (WebSocket hot-reload)
6. Track revision history between cycles
7. Approve/reject with final verdict

### Architecture

```
┌─────────────────────────────────────────────────┐
│  Reviewer Tool (localhost:7200)                  │
│  ┌──────────────┬──────────────────────────────┐ │
│  │  Project List │  Live Preview    │  Review   │ │
│  │  (sidebar)    │  (center iframe) │  Panel    │ │
│  └──────────────┴──────────────────────────────┘ │
└─────────────────────────────────────────────────┘
         │                          │
         ▼                          ▼
┌─────────────────────────────────────────────────┐
│  Review Server (Python/FastAPI on :7200)          │
│  - Auto-discovers projects via review_config*.json│
│  - Serves prototype files for iframe              │
│  - Saves feedback to review_feedback.json         │
│  - Writes rebuild instructions to rebuild_queue/  │
│  - WebSocket broadcasts on rebuild completion     │
└─────────────────────────────────────────────────┘
         │
         │ rebuild instruction files
         ▼
┌─────────────────────────────────────────────────┐
│  Genesis Hand (Claude Code)                       │
│  - Reads rebuild_queue/*.json                     │
│  - Edits HTML directly (targeted, not full S4)    │
│  - Calls /api/notify/rebuild-complete             │
│  - UI auto-refreshes via WebSocket                │
└─────────────────────────────────────────────────┘
```

### Key Decisions

| Decision | Choice | Alternatives Considered |
|----------|--------|------------------------|
| **Rebuild engine** | **(A) Claude Code edits HTML directly** | (B) Re-run full S4 builder pipeline — too slow for "make logo bolder". (C) Haiku targeted edits — cheaper but less capable, insufficient for layout changes. |
| **Port** | **7200 (separate service)** | Extend command center on 7100 — rejected, separate concern deserves own lifecycle. |
| **Scope for v1** | **HTML prototypes only** | Including Swift apps — rejected, need different review flow (screenshots, not iframes). |
| **Persistence** | **JSON files (existing pattern)** | SQLite — overkill for current volume. Migrate later if needed. |
| **Revision tracking** | **File archiving (review_history/)** | Git-based diffs — more complex, less auditable for non-technical review. |
| **Rebuild communication** | **Instruction files in rebuild_queue/** | Direct API call to spawn Claude Code — too tightly coupled. Files are decoupled, survive server restarts. |

### API Endpoints

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/` | GET | Serves reviewer.html |
| `/api/projects` | GET | Lists all discoverable projects |
| `/api/project/{id}` | GET | Returns config + feedback + history for a project |
| `/api/project/{id}/feedback` | POST | Saves section feedback, archives previous version |
| `/api/project/{id}/rebuild` | POST | Writes rebuild instruction to rebuild_queue/ |
| `/api/notify/rebuild-complete` | POST | Marks rebuild done, broadcasts via WebSocket |
| `/preview/{id}/{path}` | GET | Serves prototype files for iframe (path-traversal protected) |
| `/ws` | WebSocket | Broadcasts reload events to connected clients |

### The Rebuild Loop

```
Founder reviews section → leaves feedback → clicks "Rebuild"
    ↓
Server writes rebuild_queue/rebuild_{section}_{timestamp}.json
    ↓
Genesis Hand (Claude Code) reads instruction, edits HTML directly
    ↓
Hand calls POST /api/notify/rebuild-complete
    ↓
WebSocket broadcasts → iframe hot-reloads
    ↓
Founder sees the change. Approves or revises again.
```

**Max 2 revision cycles per section** (per `roles/reviewer.md` governance). After 2, escalates.

## Consequences

**Positive:**
- Founder has a single URL for all prototype review
- Real-time iteration loop (feedback → rebuild → see result)
- Full revision history for audit trail
- Decoupled architecture — server and builder operate independently

**Negative / Risks:**
- Rebuild requires an active Genesis Hand (Claude Code) session — no daemon watches the queue yet
- HTML-only scope means Swift/native prototypes need a separate review flow later
- VX v2 project preview won't work (SwiftUI path, not HTML)

## Files

| File | Role |
|------|------|
| `command_center/review_server.py` | Backend — FastAPI, 7 endpoints + WebSocket |
| `command_center/reviewer.html` | Frontend — 3-column UI |
| `command_center/REVIEWER_GUIDE.md` | Operating guide |
