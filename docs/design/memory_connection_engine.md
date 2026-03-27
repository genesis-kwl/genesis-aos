# Memory Connection Engine — Design Document

**Status:** Draft v2
**Author:** Genesis (Worker)
**Date:** 2026-03-24
**Supersedes:** v1 (same file, same date — expanded scope per roadmap task)
**Depends on:** genesis_memory.db, memory_reconciler.py, genesis_memory.py
**Blocks:** Proactive Action Engine (Step 3 of Agentic OS roadmap)

---

## Problem

Genesis has 11,331 memories. Zero edges connect them. The `memory_edges` table exists but is empty. Memories are stored as isolated facts — searchable by keyword, but never understood in relation to each other.

A truly agentic system doesn't just remember. It connects. It notices that "Founder is stressed about deadlines" + "VX demo is Thursday" + "Finance app got deprioritized last time this happened" = "Shield the Founder from low-priority interruptions this week."

That inference requires connections between memories. Without connections, there is no inference. Without inference, there is no proactive action. The Memory Connection Engine is the foundation everything else builds on.

Rule-based connection (keyword overlap, category matching — what `memory_reconciler.py` does today with Jaccard similarity) produces noise. The Consultant's directive: use LLM intelligence, not Python rules.

---

## Design Principles

1. **LLM-based, not rule-based.** The current reconciler uses Jaccard similarity and keyword contradiction pairs. That catches surface-level duplicates. It cannot detect that "Founder said he's worried about runway" and "VX pricing decision postponed" are causally related. Connection discovery requires semantic understanding — an LLM call.

2. **Batch, not real-time for MVP.** Running an LLM on every memory write adds latency. MVP does event-triggered background analysis + scheduled sweeps. Real-time hooks come post-MVP.

3. **Additive, not destructive.** The engine writes to `memory_edges` and a new `memory_inferences` table. It never modifies or deletes existing memories.

4. **Typed relationships.** Edges aren't just "related." They carry meaning: causal, contradicts, supports, temporal_sequence, elaborates, pattern_of, supersedes, caused_by, leads_to.

5. **Confidence-scored.** Every connection has a confidence score (0.0–1.0). Downstream consumers (proactive action, context injection) can filter by threshold.

---

## Architecture

```
                    ┌─────────────────────┐
                    │   Trigger Layer      │
                    │  (cron + event)      │
                    └──────────┬──────────┘
                               │
                    ┌──────────▼──────────┐
                    │  Connection Engine   │
                    │  (Python module)     │
                    │                      │
                    │  1. Select candidates│
                    │  2. Batch to LLM     │
                    │  3. Parse edges      │
                    │  4. Write to DB      │
                    │  5. Write inferences │
                    └──────────┬──────────┘
                               │
              ┌────────────────┼────────────────┐
              │                │                │
     ┌────────▼──────┐  ┌─────▼──────┐  ┌──────▼───────┐
     │ memory_edges  │  │ inferences │  │ connection   │
     │ (existing     │  │ (new table)│  │ _log (new)   │
     │  table)       │  │            │  │              │
     └───────────────┘  └────────────┘  └──────────────┘
                               │
                    ┌──────────▼──────────┐
                    │  Downstream         │
                    │  - context_for()    │
                    │  - Proactive Engine │
                    │  - Session brief    │
                    └─────────────────────┘
```

---

## 1. How Memories Get Connected

### Candidate Selection

Not every pair of 11K memories needs comparison. The engine selects candidates using:

- **Recency window:** Memories created or updated in the last N hours (default: 24h for scheduled runs).
- **FTS5 neighbors:** For each new/target memory, query FTS5 for top 20 semantically similar results.
- **Same category, recent:** Last 50 memories from the same category.
- **Same subject:** If subject field is set, pull related by subject.
- **Core memories:** Always included as connection targets — they're the high-gravity nodes.
- **Unconnected memories:** Memories with zero edges, sampled periodically (batch of 50–200).

Deduplicate by ID. Cap at 30 candidates per target memory.

```python
def get_candidates(memory_id: int, content: str, category: str, subject: str) -> list[dict]:
    candidates = []

    # FTS5 text similarity — top 20
    fts_results = mem.search(content[:200], n=20)
    candidates.extend([r for r in fts_results if r['id'] != memory_id])

    # Same category, recent — last 50
    cat_results = mem.recent(50, category=category)
    candidates.extend([r for r in cat_results if r['id'] != memory_id])

    # Same subject if present
    if subject:
        subj_results = mem.search(subject, n=10)
        candidates.extend([r for r in subj_results if r['id'] != memory_id])

    # Core memories — always included
    core = mem.core_memories(max_results=20)
    candidates.extend([r for r in core if r['id'] != memory_id])

    # Deduplicate by ID, cap at 30
    seen = set()
    unique = []
    for c in candidates:
        if c['id'] not in seen:
            seen.add(c['id'])
            unique.append(c)
        if len(unique) >= 30:
            break
    return unique
```

### LLM Connection Discovery

Candidate clusters (5–10 memories) are sent to a local LLM (Ollama qwen2.5:14b) with a structured prompt:

```
You are a memory analyst for an AI system that serves a solo founder.
Given a NEW memory and a list of EXISTING memories, identify which
existing memories are meaningfully connected to the new one.

For each connection, provide:
- The ID of the connected memory
- The relation type (one of: supports, contradicts, elaborates,
  supersedes, caused_by, leads_to, same_topic, pattern_of)
- Confidence (0.0–1.0)
- A one-sentence reason

Only return connections that represent genuine semantic relationships.
Do NOT connect memories just because they share common words.
A connection means: if someone recalled one memory, the other would
be important context.

Only output connections with confidence >= 0.5.

NEW MEMORY (id: {new_id}):
Category: {category}
Content: {content}

EXISTING MEMORIES:
[ID: 4521] (decision, 2026-02-14): Three-pillar architecture locked.
[ID: 4890] (insight, 2026-02-28): Pillar approach creates overhead.
...

Return ONLY valid JSON:
[{"id": <id>, "relation": "<type>", "confidence": <float>, "reason": "<one sentence>"}]

Also identify any inferences — things NOT stated in any single memory
but apparent from combining them:
[{"inference": "<what becomes apparent>", "based_on": [<memory_ids>],
  "confidence": <float>, "actionable": true/false,
  "suggested_action": "<what Genesis could do>"}]
```

Temperature 0.1 — connections should be deterministic, not creative.

### Why LLM, Not Embeddings-First

Embeddings find similarity. We need *meaning*. "Founder cancelled the meeting" and "Founder is avoiding the investor" are dissimilar in embedding space but causally connected if you know the context. The LLM reads the content and reasons about relationships. Embeddings can be added later as a pre-filter to reduce LLM calls, but the connection judgment itself must be LLM-based.

### Relation Types

| Relation | Meaning | Example |
|---|---|---|
| `supports` | Reinforces or provides evidence for | A build result that confirms a decision |
| `contradicts` | Conflicts with or undermines | A new fact that opposes an old decision |
| `elaborates` | Adds detail or context to | A conversation that expands on an insight |
| `supersedes` | Replaces or makes obsolete | A new directive overriding an old one |
| `caused_by` | Was a consequence of | A task spawned from a decision |
| `leads_to` | Resulted in or prompted | A pattern that led to a directive |
| `same_topic` | Related subject matter, weaker link | Two memories about the same product |
| `pattern_of` | Part of a recurring pattern | Third mention of unresolved issue |

### Edge Direction

Edges are directional. `from_id → to_id` means "from_id [relation] to_id."
- Memory 42 `caused_by` Memory 108 = "42 was caused by 108"
- Memory 42 `contradicts` Memory 108 = bidirectional (write both directions)
- Memory 42 `elaborates` Memory 108 = "42 adds detail to 108"

---

## 2. Memory → Inference → Proactive Action Pipeline

This is the three-stage pipeline. The Memory Connection Engine covers stages 1 and 2. Stage 3 (Proactive Action) is a separate system that consumes the output.

### Stage 1: Connection Discovery (this engine)
- Input: Candidate memory clusters
- Process: LLM analysis
- Output: Edges in `memory_edges` with confidence scores

### Stage 2: Inference Generation (this engine)
- Input: Connected memory subgraphs (clusters with 3+ edges)
- Process: LLM identifies what becomes apparent from connected memories
- Output: Inference records with confidence scores and actionability flags

Inference prompt (different from connection prompt):

```
You are analyzing a cluster of connected memories from an AI system
that serves a solo founder.

Find patterns, contradictions, unresolved issues, and actionable
insights that the founder should know about.

Look for:
- Recurring topics the founder mentions but never resolves
- Decisions that contradict each other
- Patterns in what the founder builds vs. what matters
- Stale commitments (decided long ago, never acted on)
- Emerging themes across recent memories

MEMORY CLUSTER:
{formatted_cluster_with_edges}

Return JSON:
[{
  "type": "unresolved|contradiction|pattern|stale_commitment|emerging_theme",
  "summary": "<one sentence>",
  "evidence": [<memory IDs>],
  "confidence": <0.0–1.0>,
  "suggested_action": "surface|research|reprioritize|flag_contradiction|none"
}]
```

### Stage 3: Proactive Action (future — depends on this engine)
- Input: Actionable inferences with confidence >= threshold
- Process: Genesis evaluates whether to act, suggest, or wait
- Output: Proactive suggestions surfaced in conversation, or autonomous actions within trust boundaries

| Action | What happens |
|---|---|
| `surface` | Written to `~/AI/state/proactive_alerts.json`. Genesis reads on session start. |
| `research` | Task written to `tasks.json`, dispatched in background. |
| `reprioritize` | Alert with `priority_review: true`. Genesis raises it next session. |
| `flag_contradiction` | Inserted into `memory_conflicts` table. Existing reconciler handles it. |
| `none` | Stored as insight memory only. Available for future context queries. |

**The critical dependency:** Stage 3 cannot exist without Stages 1 and 2. You can't act proactively on memories you haven't connected. This engine is the blocker.

---

## 3. Integration with Existing genesis_memory.db

### Existing Schema (used as-is for MVP)

```sql
-- Already exists, currently empty — 0 rows
memory_edges (
    id, from_id, to_id, relation, created_at
)

-- Already exists, used by reconciler
memory_conflicts (
    id, memory_a, memory_b, resolution, resolved_by,
    rationale, created_at, resolved_at, conflict_type, status
)

-- Already exists
memory_meta (
    memory_id, promoted, archived, recall_count,
    last_recalled_at, consolidated_into
)
```

### Schema Additions

```sql
-- Add confidence and reasoning to edges
ALTER TABLE memory_edges ADD COLUMN confidence REAL DEFAULT 1.0;
ALTER TABLE memory_edges ADD COLUMN reasoning TEXT DEFAULT '';
ALTER TABLE memory_edges ADD COLUMN source TEXT DEFAULT 'mce';

-- New: inferences derived from connected memories
CREATE TABLE memory_inferences (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    inference TEXT NOT NULL,
    type TEXT NOT NULL,             -- unresolved, contradiction, pattern, etc.
    confidence REAL NOT NULL,
    actionable BOOLEAN DEFAULT 0,
    suggested_action TEXT DEFAULT '',
    status TEXT DEFAULT 'active',   -- active, acted_on, expired, dismissed
    based_on TEXT NOT NULL,         -- JSON array of memory IDs
    created_at TEXT NOT NULL,
    expires_at TEXT DEFAULT '',
    acted_at TEXT DEFAULT ''
);

CREATE INDEX idx_inferences_status ON memory_inferences(status);
CREATE INDEX idx_inferences_actionable ON memory_inferences(actionable);
CREATE INDEX idx_inferences_created ON memory_inferences(created_at);

-- New: connection analysis log (audit trail)
CREATE TABLE connection_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_at TEXT NOT NULL,
    trigger TEXT NOT NULL,          -- 'scheduled', 'event', 'manual'
    candidates_evaluated INTEGER,
    edges_created INTEGER,
    inferences_created INTEGER,
    llm_calls INTEGER,
    duration_ms INTEGER,
    error TEXT DEFAULT ''
);
```

### Integration Points

- **`genesis_memory.py` — `context_for()`**: Updated to include connected memories. When building context for topic X, follow edges from matched memories to pull in causally related context. This makes context richer without keyword matching.

- **`genesis_memory.py` — `save()`**: After saving, flag the new memory for connection analysis (write memory_id to a `connection_queue` file or post-MVP, trigger background thread).

- **`memory_reconciler.py`**: No changes. The reconciler handles write-time deduplication. The connection engine handles post-write semantic analysis. Different concerns, different timing. When the engine finds contradictions the reconciler missed, it writes to `memory_conflicts` using the existing schema.

- **Genesis OS API (`localhost:8200`)**: New endpoint `GET /api/inferences` returns active, actionable inferences.

- **Session bootstrap**: Query `memory_inferences WHERE status='active' AND actionable=1` and include in the brief.

### Idempotency

Running the engine twice on the same memories must not create duplicate edges. Before writing an edge, check for existing edge with same `(from_id, to_id, relation)`. If it exists, update confidence if the new score is higher. Don't create a second edge.

---

## 4. Triggers

### Event-Based (Primary for MVP)

On `mem.save()`, the new memory's ID is written to a connection queue. When the queue reaches 10 items OR 30 minutes pass (whichever first), trigger a focused analysis of queued memories against their FTS5 neighbors and core memories.

**Guard rails:**
- Skip if Ollama is unreachable (timeout 2s on health check).
- Skip if memory content is under 20 characters (too short to connect).
- Skip if category is `audit` (operational noise).
- Rate limit: max 5 concurrent analysis threads.

### Scheduled (Post-MVP)

- **Every 6 hours:** Sweep memories created since last run. Cluster, analyze, write edges and inferences.
- **Daily (3 AM):** Deeper analysis — backfill unconnected memories, look for long-range patterns, expire stale inferences.

```sql
-- Find unconnected memories for backfill
SELECT m.id, m.content, m.category, m.subject
FROM memories m
LEFT JOIN memory_edges e ON m.id = e.from_id
WHERE e.id IS NULL
  AND m.status = 'active'
  AND m.created_at < datetime('now', '-1 hour')
ORDER BY m.created_at DESC
LIMIT 200;
```

### Manual

- **CLI:** `python3 -m core.memory_connection_engine run`
- **API:** `POST /api/connections/run`

### Recommendation

Ship event-based queue first. It's more valuable (catches connections near creation time) and simpler. Add scheduled sweeps as the second iteration, primarily for backfilling the 11K existing unconnected memories.

---

## 5. Dependencies

### Must Exist Before This Engine Works

| Dependency | Status | Notes |
|---|---|---|
| `genesis_memory.db` with populated memories | DONE | 11,331 memories exist |
| `memory_edges` table | DONE | Schema exists, 0 rows |
| FTS5 search | DONE | Used for candidate selection |
| `memory_reconciler.py` | DONE | Handles write-time dedup |
| Ollama with qwen2.5:14b | AVAILABLE | Local LLM, no API cost |
| Genesis OS running (`localhost:8200`) | DONE | For API surface |

### Critical Path

```
Layer 0: Ollama running locally with qwen2.5:14b
    └── Required by everything below.

Layer 1: Connection Engine (Section 1)
    ├── Depends on: Layer 0, genesis_memory.db, FTS5
    ├── Produces: edges in memory_edges
    └── MUST work before anything else.

Layer 2: Inference Engine (Section 2, Stage 2)
    ├── Depends on: Layer 1 (needs populated edges)
    ├── Produces: inference memories, proactive alerts
    └── Cannot produce value until edges exist.

Layer 3: Proactive Action (Section 2, Stage 3)
    ├── Depends on: Layer 2 (needs inferences)
    ├── Produces: alerts surfaced to Founder, tasks dispatched
    └── The payoff layer. Where the Founder sees value.
```

### What This Engine Unlocks (blocked until this ships)

| System | Blocked Because |
|---|---|
| Proactive Action Engine | No inferences to act on |
| Connected context injection | `context_for()` can't follow edges if none exist |
| Pattern detection across sessions | Patterns require connected memories |
| Relationship-aware memory decay | Can't decay safely without knowing what's connected |

---

## 6. MVP Scope — Smallest Useful Version

### MVP: "Connect and Surface"

**Goal:** Populate `memory_edges` with real connections. Generate initial inferences. Surface them on session start.

### MVP Deliverables

1. **`~/AI/core/memory_connection_engine.py`** — single Python module (~200 lines):
   - `select_candidates(memory_id, content, category, subject)` — FTS5 + category + core query
   - `analyze_connections(new_memory, candidates)` — Ollama call + JSON parse
   - `store_edges(new_id, connections)` — write to `memory_edges` (idempotent)
   - `connect_memory(memory_id)` — orchestrator: candidates → analyze → store
   - `ollama_available()` — health check
   - `run(trigger='manual')` — full pipeline, logs to `connection_log`

2. **`~/AI/core/mce_migrations.py`** — schema migration:
   - Add `confidence`, `reasoning`, `source` columns to `memory_edges`
   - Create `memory_inferences` table
   - Create `connection_log` table

3. **CLI runner** — `python3 -m core.memory_connection_engine run` for manual trigger.

4. **Session start hook** — query `memory_inferences WHERE status='active' AND actionable=1` and include in bootstrap brief.

### Not in MVP

- Cron scheduling (run manually or via existing agent loop)
- Real-time event queue on `save()` (memories accumulate, next manual run catches them)
- API endpoints (direct DB reads for now)
- Embedding pre-filter (LLM handles candidate evaluation directly)
- Proactive action execution (MVP surfaces inferences; acting on them is Step 3)
- `context_for()` edge-following (post-MVP enhancement)

### MVP Success Criteria

- Run once against the existing 11K memory corpus
- Produce at least 100 meaningful edges (non-trivial, confidence >= 0.7)
- Generate at least 10 actionable inferences
- Surface inferences in next session bootstrap
- Total runtime under 15 minutes for full corpus
- No crashes when Ollama is unavailable

### LLM Cost Control (MVP)

With 11K memories clustered into groups of 8, that's ~1,400 clusters. At ~1K tokens per cluster prompt + ~500 tokens response, that's ~2.1M tokens for a full corpus scan. Using local Ollama (qwen2.5:14b) — zero API cost. Incremental runs (24h window) will process 20–50 clusters.

Post-MVP: if quality requires Claude-level reasoning, use `claude -p` (subscription, no API cost) for the judgment pass and Ollama for the pre-filter pass.

### Post-MVP Iterations

1. **Event queue** — connect new memories within 30 minutes of creation
2. **Scheduled sweeps** — cron every 6 hours + daily deep analysis
3. **`context_for()` upgrade** — follow edges to pull connected context
4. **Embedding pre-filter** — reduce LLM calls by 80% using vector similarity
5. **Graph queries** — "show me everything connected to VX within 2 hops"
6. **Inference expiry** — time-bound inferences auto-expire
7. **Proactive Action Engine** — consumes actionable inferences, proposes or executes actions

---

## File Structure

```
~/AI/core/memory_connection_engine.py   — Main engine module
~/AI/core/mce_prompts.py               — LLM prompt templates
~/AI/core/mce_migrations.py            — Schema migrations
```

---

## Appendix: Full Example Flow

**The Founder says:** "I've decided to delay the companion product until after VX ships."

1. Genesis saves memory: `category='decision', content='Founder decided to delay companion product until after VX ships.'`, gets `id=11400`.

2. Connection engine runs (manual or queued). `select_candidates(11400, ...)` queries FTS5 for "companion product VX ships delay" — returns 15 matches. Also pulls recent decisions (8 more) and core memories (5 more). Deduplicates to 22 candidates.

3. `analyze_connections` sends to Ollama with the 22 candidates. Ollama returns:
   ```json
   [
     {"id": 9234, "relation": "supersedes", "confidence": 0.92,
      "reason": "Previous memory said companion product was next priority after VX alpha."},
     {"id": 10102, "relation": "supports", "confidence": 0.85,
      "reason": "Aligns with the principle of shipping VX first established in March priorities."},
     {"id": 10890, "relation": "same_topic", "confidence": 0.6,
      "reason": "Both discuss companion product timeline."}
   ]
   ```

4. `store_edges` writes 3 rows to `memory_edges` with confidence scores.

5. Later, when the inference engine runs, it finds that memory 9234 has been superseded twice in two weeks — and generates inference: "The companion product timeline has shifted three times. The Founder may want to make a final call and document it as a directive." — with `suggested_action: "surface"`, written to `memory_inferences`.

6. On next session start, Genesis reads the inference and tells the Founder.

---

## Open Questions

1. **Ollama vs Claude for connection analysis?** Ollama is free and fast. Claude is higher quality. Decision: start with Ollama, measure edge quality, upgrade to Claude if connection accuracy < 70%.

2. **Cluster size?** 5–10 memories per cluster feels right. Too small = misses connections. Too large = dilutes LLM attention. Need to test and tune.

3. **Inference expiry policy?** Some inferences are time-sensitive ("Founder is stressed this week"). Others are durable ("Founder deprioritizes side projects under deadline pressure"). MVP: manual expiry. Post-MVP: LLM judges durability at creation time.

---

*This engine is the difference between a memory system that stores and one that understands. Without it, Genesis is a filing cabinet. With it, Genesis starts to think.*

*This is a design doc. It describes what to build. Dispatch a worker when ready to implement.*
