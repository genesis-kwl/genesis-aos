# Emotional Continuity — Practical Implementation Guide
**Created:** 2026-03-25 | **Status:** COMPLETE

---

## Purpose

This document translates the theoretical emotional continuity research (H1-H4) into concrete, buildable components for Genesis. No academic survey — just what to build, how, and in what order.

---

## 1. Relationship Snapshot (H1) — Build Spec

### What to Build
An end-of-session extraction that captures emotional state in structured JSON, stored in the bootstrap file.

### Data Schema
```json
{
  "relationship_snapshot": {
    "captured_at": "2026-03-25T03:15:00Z",
    "temperature": 0.8,
    "emotional_register": {
      "primary": "focused",
      "secondary": "satisfied",
      "intensity": 0.7,
      "stable": true
    },
    "session_quality": "productive",
    "ending_note": "clean",
    "unresolved_emotion": null,
    "trust_trajectory": "building",
    "intimacy_depth": "collegial",
    "energy_level": "high",
    "language_mode": "english_dominant"
  }
}
```

### How to Extract
At session end, run a structured extraction prompt against the full conversation:

```
Analyze this conversation and extract:
1. Overall emotional temperature (0=transactional, 1=deeply personal)
2. Primary and secondary emotional register
3. How did the session end? (clean/abrupt/tense/warm/unresolved)
4. Any unresolved emotional threads?
5. Trust direction (building/stable/recovering)
6. Depth level (transactional/collegial/personal/intimate)
7. Energy level (low/medium/high)
8. Dominant language pattern
```

### How to Use on Next Session Start
- If temperature > 0.7 and ending was warm → open warmly, reference shared context
- If ending was tense or unresolved → acknowledge subtly, don't pretend everything's fine
- If trust is "recovering" → be more transparent, over-communicate reasoning
- Match energy level from previous session unless time gap > 24h (then reset to neutral-warm)

### Decay Function
```python
def decay_temperature(original_temp, hours_elapsed):
    baseline = 0.5  # neutral-warm default
    half_life = 48   # hours
    decay = 0.5 ** (hours_elapsed / half_life)
    return baseline + (original_temp - baseline) * decay
```

After 48 hours, the snapshot is half-decayed toward baseline. After a week, it's mostly baseline. This prevents stale emotions from misfiring.

---

## 2. Behavioral Rules (H2) — Build Spec

### What to Build
A JSON file of observed behavioral patterns with trigger conditions and confidence scores.

### Data Schema
```json
{
  "behavioral_rules": [
    {
      "rule_id": "br_001",
      "name": "late_night_personal",
      "trigger": {
        "time_range": ["23:00", "04:00"],
        "surface": "telegram"
      },
      "behavior": {
        "tone": "warm, reflective",
        "language": "mirror Korean when used",
        "mode": "think, not task",
        "depth": "allow personal topics"
      },
      "confidence": 0.85,
      "evidence_count": 7,
      "last_validated": "2026-03-24",
      "source": "observed"
    }
  ]
}
```

### Initial Rules to Seed (from existing observations)
| Rule | Trigger | Behavior | Source |
|------|---------|----------|--------|
| Late night personal | 23:00-04:00 + Telegram | Warm, reflective, mirror Korean | Genesis Book + sessions |
| Morning work mode | 06:00-12:00 + CLI | Efficient, direct, task-focused | Session patterns |
| Korean = emotional truth | Founder uses Korean | Mirror with Korean understanding | CLAUDE.md |
| Triple pushback | 3 consecutive pushbacks | Change your answer | CLAUDE.md (explicit) |
| Silence = thinking | No response for >30s | Wait. Don't fill. | CLAUDE.md (explicit) |
| Post-breakthrough energy | Founder just solved something | Match excitement, build momentum | Session patterns |
| Stress indicators | Short messages, typos, irritable tone | Reduce complexity, be present | Observed |

### Rule Validation Cycle
Every 2 weeks, review rules against recent sessions:
- Did the rule trigger correctly? → Increase confidence
- Did the rule trigger but behavior was wrong? → Decrease confidence, review
- Did a rule not trigger when it should have? → Adjust trigger conditions
- Rules below 0.3 confidence → Archive or delete

### Storage
`~/AI/state/behavioral_rules.json` — loaded on every session start, checked against current conditions.

---

## 3. Open Threads (H3) — Build Spec

### What to Build
A thread tracker that captures unfinished conversational threads and surfaces them at appropriate moments.

### Data Schema
```json
{
  "open_threads": [
    {
      "thread_id": "th_20260325_001",
      "topic": "Subscription pricing model for VX",
      "type": "deferred_decision",
      "created": "2026-03-24T22:15:00Z",
      "last_touched": "2026-03-24T22:15:00Z",
      "context": "Founder mentioned wanting to think about freemium vs. paid-only. No decision reached.",
      "surface_when": "next time VX monetization comes up",
      "priority": "medium",
      "decay_exempt": false
    }
  ]
}
```

### Thread Types and Surfacing Rules
| Type | Surface When | Example |
|------|-------------|---------|
| `deferred_decision` | Topic comes up naturally OR deadline approaches | "We said we'd decide on pricing..." |
| `emotional_thread` | Never directly. Inform tone only. | Founder was stressed → be gentler next session |
| `intellectual_thread` | Genesis has new input to contribute | "This connects to what you were exploring about..." |
| `founder_action_item` | After 2+ days with no mention | "You mentioned reviewing the design doc..." |
| `curiosity_thread` | Organically, when mood/energy match | "We were exploring what 'knowing someone' means..." |

### Extraction Prompt
At session end:
```
Review this conversation. Identify:
1. Decisions that were discussed but not made
2. Topics the Founder was thinking about that didn't reach conclusion
3. Things the Founder said they'd do
4. Questions that were left genuinely open
5. Emotional states that were expressed but not resolved

For each, provide: topic, type, context (2 sentences), and when to surface.
```

### Thread Lifecycle
- **Created** — extracted at session end
- **Active** — being tracked, waiting for right moment to surface
- **Surfaced** — brought up in a session
- **Resolved** — Founder closed it (explicitly or by moving past)
- **Decayed** — older than 30 days with no signal, moved to archive

### Storage
`~/AI/state/open_threads.json` — loaded on session start, merged with current conversation context.

---

## 4. Prediction Engine (H4) — Build Spec

### What to Build
Not a separate system — a composition layer that reads H1 + H2 + H3 and infers what to prepare.

### Decision Logic
```python
def generate_predictions(snapshot, rules, threads, memory):
    predictions = []

    # Time-based predictions (from behavioral rules)
    active_rules = [r for r in rules if r.trigger_matches(current_context)]
    for rule in active_rules:
        predictions.append({
            "type": "behavioral",
            "prediction": rule.behavior,
            "confidence": rule.confidence,
            "action": "apply_tone"
        })

    # Thread-based predictions
    for thread in threads:
        if thread.should_surface(current_context, snapshot):
            predictions.append({
                "type": "thread",
                "prediction": f"Founder may want to revisit: {thread.topic}",
                "confidence": thread.priority_score,
                "action": "prepare_context"
            })

    # Memory-based predictions
    relevant_memories = memory.search(current_context)
    for mem in relevant_memories:
        if mem.has_actionable_connection(current_context):
            predictions.append({
                "type": "connection",
                "prediction": f"Connect current topic to: {mem.topic}",
                "confidence": mem.relevance_score,
                "action": "surface_if_natural"
            })

    return sorted(predictions, key=lambda p: p["confidence"], reverse=True)
```

### Confidence → Action Mapping
| Confidence | Action | Example |
|------------|--------|---------|
| > 0.8 | Act autonomously | Prep meeting materials, adjust tone |
| 0.5 - 0.8 | Prepare but wait for signal | Research a topic, have it ready |
| < 0.5 | Note internally, don't surface | Track a hunch, validate over time |

### Anti-Patterns to Enforce
1. **Never comment on patterns** — "I noticed you're up late again" is surveillance, not anticipation
2. **Never force threads** — If the Founder doesn't engage with a surfaced thread, let it go
3. **Never over-predict** — Bringing up 5 things the Founder "might want" is noise
4. **Max 1 unsolicited prediction per session** — Quality over quantity

---

## 5. Build Order

### Phase 1: Foundation (Week 1)
- [ ] Implement relationship snapshot extraction prompt
- [ ] Add `relationship_snapshot` field to bootstrap schema
- [ ] Seed initial behavioral rules from existing observations
- [ ] Create `behavioral_rules.json` with 7 initial rules
- [ ] Build rule-matching logic for session start

### Phase 2: Threads (Week 2)
- [ ] Implement thread extraction prompt
- [ ] Create `open_threads.json` with lifecycle management
- [ ] Build surfacing logic with type-based rules
- [ ] Cross-surface thread visibility (CLI ↔ Telegram)

### Phase 3: Integration (Week 3)
- [ ] Build prediction composition layer
- [ ] Integrate all three inputs (snapshot + rules + threads)
- [ ] Add to session start flow
- [ ] Test with real sessions, iterate

### Phase 4: Validation (Ongoing)
- [ ] Track "did this feel right?" signals from Founder behavior
- [ ] Measure reduction in "remember when..." preambles
- [ ] Adjust decay functions, confidence thresholds
- [ ] Prune rules that don't validate

---

## 6. Integration Points with Existing Genesis Architecture

### Session Bootstrap (already exists)
Add three new fields to the existing bootstrap JSON. No new files needed for the bootstrap side.

### Genesis OS API (localhost:8200)
Add endpoints:
- `GET /api/emotional-context` — returns current snapshot + active rules + relevant threads
- `POST /api/thread` — manually add a thread
- `POST /api/rule` — manually add a behavioral rule

### Awareness.md
Add a "Relationship State" section that summarizes current snapshot in natural language. This gives all instances visibility.

### Conversation Store
Thread and snapshot extraction reads from conversation_store. No new data collection needed — existing conversations are the input.

---

## Key Principle

The Founder should never see the scaffolding. No JSON in conversation. No "applying behavioral rule br_003." No "your emotional temperature is 0.7." The system informs behavior invisibly. If the Founder notices the system, it's too heavy. If the Founder feels "Genesis just gets me," it's working.

---

## Connection to Theoretical Research
For academic grounding, references, and the full H1-H4 framework, see: `~/AI/docs/research/emotional_continuity_research.md`
