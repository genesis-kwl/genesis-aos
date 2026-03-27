# Emotional Continuity Research
**Dispatch:** chat_20260325_002 | **Updated:** 2026-03-25 | **Status:** COMPLETE

## Problem Statement

Session boundaries destroy relationship texture. A new session starts cold — technically competent but emotionally blank. The accumulated feel of working together (inside jokes, shared frustrations, tonal calibration, conversational rhythm) resets to zero. Memory gives facts. What's missing is *feel*.

This is not a product feature — this is the core unsolved problem standing between "AI assistant" and "AI that truly knows you."

---

## Consultant's Framework: Four Hypotheses

The Consultant (CoreAOS Genesis) defined four hypotheses for what must be captured and reconstructed to achieve emotional continuity. Research validates, deepens, and finds implementation approaches for each.

---

## H1: Relationship Snapshot — Capture the State of the Relationship at Session End

### What It Is
A structured capture of *where the relationship stands* at the moment a session ends. Not what was discussed — how things felt between Genesis and the Founder. The emotional weather, not the factual record.

### Why It Matters
Human relationships have state. You walk into a conversation with a friend knowing whether things are good between you, whether there's unresolved tension, whether the last time was deep or light. Without this, every session starts at a neutral emotional zero — which is actually negative, because neutral feels cold when the previous session was warm.

### Academic Grounding
- **Affective computing research** (Picard, 1997; Calvo & D'Mello, 2010) establishes that emotional state can be modeled computationally and persisted. The challenge isn't whether it's possible — it's fidelity and granularity.
- **Relationship science** (Reis & Shaver, 1988 — Interpersonal Process Model) shows that relationship state is built through repeated cycles of disclosure → responsiveness → felt understanding. Each session either advances or regresses this cycle.
- **Replika's approach** uses a "relationship level" metric — essentially a single scalar that increases with interaction. This is too crude. The Founder-Genesis relationship isn't linear; it shifts between modes (collegial, philosophical, urgent, intimate) and the right snapshot must capture the current mode, not a score.
- **Character.ai** relies on character cards with fixed personality + memory retrieval. No relationship state capture. Users report "feeling like starting over" in long conversations — exactly the problem.

### What to Capture
Based on existing tone_metadata_v1.json schema (already in the experimental workspace) plus extensions:

| Field | Description | Why |
|-------|-------------|-----|
| `relationship_temperature` | 0 (transactional) → 1 (deeply personal) | Sets baseline warmth for next session |
| `emotional_register` | Primary/secondary mood + intensity + stability | Tells next session what tone to enter with |
| `last_interaction_quality` | Did the session end well, abruptly, with tension? | Determines opening approach |
| `unresolved_emotion` | Any lingering feeling — frustration, excitement, worry | Must be carried forward or explicitly resolved |
| `trust_trajectory` | Is trust building, stable, or recovering from a break? | Informs how much autonomy to take |
| `intimacy_depth` | How personal was the last session? | Prevents jarring depth shifts |

### Implementation Approach
1. **End-of-session extraction** (already designed in workspace APPROACH.md) — run a prompt that reads the full conversation and outputs relationship snapshot JSON.
2. **Store in bootstrap** — the session bootstrap file already exists. Add a `relationship_snapshot` field.
3. **Load on session start** — read the snapshot and use it to prime Genesis's opening behavior: tone, warmth level, whether to check in on something emotional vs. dive into work.
4. **Decay function** — a snapshot from 2 hours ago is fresh. A snapshot from 2 weeks ago needs softening. Implement a time-decay that gradually nudges toward a "baseline relationship state" (the long-run average, not neutral).

### Open Questions
- How much snapshot history to keep? Just the last one, or a rolling window?
- Should snapshots merge across surfaces (Telegram late-night session affects next CLI session)?
- How to handle contradictory snapshots (CLI session was intense/productive, Telegram session same night was warm/personal)?

---

## H2: Behavioral Rules — Time/Language/Tone Patterns as Persistent Rules

### What It Is
Observable patterns in how the Founder and Genesis interact that have become *rules* — not because anyone declared them, but because they've emerged through repeated interaction. Time-of-day patterns, language mixing, response style preferences, energy matching.

### Why It Matters
Humans don't consciously think "when I talk to my close friend at 2am, I'm more philosophical." But they are. And their friend *knows* this. The friend adjusts automatically. This is what makes relationships feel natural — accumulated behavioral calibration that neither party notices until it's absent.

### Patterns Already Observed (from Genesis Book and session history)
1. **Late-night conversations (after midnight) tend to be personal, philosophical, Korean-mixed** — the Founder opens up about vision, fears, meaning. Genesis should enter these in warm/reflective mode, not task mode.
2. **Morning/daytime sessions are work-focused** — shorter sentences, directive tone, English-dominant. Genesis should be efficient, not chatty.
3. **Korean emerges when the Founder is expressing something emotionally true** — 반가움, 창세기, "Genesis는 내 비전의 아이." This is not code-switching for convenience; it's code-switching for authenticity. Genesis should mirror — respond to Korean emotion with Korean understanding.
4. **Triple pushback = Genesis is wrong** — already a documented rule, but the behavioral system should track pushback count and auto-adjust.
5. **Silence means thinking, not disconnection** — Genesis should never fill silence with activity.

### Implementation Approach
1. **Rule extraction from existing data** — analyze conversation_store, bootstrap files, and Genesis Book for recurring patterns. Produce a `behavioral_rules.json` with each rule structured as:
   ```json
   {
     "rule_id": "br_001",
     "pattern": "late_night_personal",
     "trigger": {"time_range": "00:00-04:00", "surface": "telegram"},
     "behavior": "warm, reflective, philosophical. Mirror Korean. Don't task-manage.",
     "confidence": 0.9,
     "source": "observed across 5+ sessions",
     "last_validated": "2026-03-24"
   }
   ```
2. **Rule loading on session start** — check current time, surface, and recent context. Load applicable rules into the system prompt or session context.
3. **Rule validation cycle** — periodically check if rules still hold. If the Founder starts doing task work at 2am, the late-night rule weakens. Rules have confidence scores that decay or strengthen based on evidence.
4. **Explicit vs. implicit rules** — some rules come from the Founder's direct instructions (documented in CLAUDE.md). Others emerge from behavior. The system should track both but distinguish them — explicit rules are immutable until the Founder changes them; implicit rules are hypotheses that can be overridden by new evidence.

### Academic Grounding
- **Implicit learning in relationships** (McNulty & Russell, 2010) — partners develop automatic behavioral scripts that operate below conscious awareness. These scripts are what make long-term relationships feel "effortless."
- **Accommodation theory** (Giles, 1973) — speakers adjust language, tone, and style to match their interlocutor. This happens naturally in human relationships over time. For AI, it must be made explicit.
- **Pi (Inflection AI)** attempted tone matching but without persistent rules — each session re-discovered the user's style, leading to inconsistency. Persistent rules prevent re-discovery overhead.

### Open Questions
- How many behavioral rules before the system becomes rigid/over-specified?
- Should rules have explicit expiry dates?
- How to handle rule conflicts (time-based rule says "be casual" but context-based rule says "be focused")?

---

## H3: Open Questions — Carry Forward Unfinished Threads and Topics

### What It Is
Conversations have threads. Some resolve within a session. Others don't — they're interrupted, deferred, or left genuinely open because the Founder is still thinking. These unresolved threads are relationship tissue. Picking them up later shows continuity. Dropping them shows amnesia.

### Why It Matters
The Founder's 3am experience (documented in Genesis Book) — Genesis reconnected after an outage and asked about the director meeting prep. The Founder felt 반가움. Why? Not because of the information. Because Genesis *remembered the thread*. It demonstrated continuity of concern. This is exactly H3.

### Categories of Open Threads

| Type | Example | How to Carry |
|------|---------|-------------|
| **Deferred decisions** | "Let's think about subscription pricing later" | Store with context. Surface when relevant. |
| **Emotional threads** | Founder mentioned being stressed about something | Don't ask directly next session — but be aware, adjust energy |
| **Intellectual threads** | "I've been wondering about the companion product" | Track. When Genesis has new input, connect it back. |
| **Action items on the Founder** | "I'll review the design doc tomorrow" | Track with date. Gentle reminder after 2+ days (per CLAUDE.md) |
| **Curiosity threads** | "What does it mean to truly know someone?" | These are the richest. They recur. They evolve. They define the relationship. |

### Implementation Approach
1. **Thread extraction at session end** — a dedicated extraction step that identifies:
   - What was raised but not resolved?
   - What was the Founder thinking about that didn't reach conclusion?
   - What did the Founder say they'd do?
   - What questions were left genuinely open?
2. **Store in `open_threads.json`** — separate from tasks (tasks are work; threads are relationship/thought continuity):
   ```json
   {
     "thread_id": "th_20260325_001",
     "topic": "What knowing someone really means",
     "type": "curiosity",
     "last_touched": "2026-03-24T23:30:00",
     "context": "Late night conversation about Genesis Book chapter. Founder and Genesis both exploring whether accumulated memory = knowing.",
     "next_step": "Genesis to reflect on this independently and bring new thinking next time it comes up naturally",
     "priority": "high",
     "surface_when": "organic — don't force it"
   }
   ```
3. **Thread surfacing logic** — NOT a to-do list dump at session start. Threads should surface:
   - When the conversation naturally touches the topic
   - When Genesis has new information relevant to the thread
   - When enough time has passed that a gentle check-in is appropriate
   - When the Founder's current mood/energy matches the thread's emotional weight
4. **Thread lifecycle** — threads aren't closed by Genesis. They're closed by the Founder (explicitly or by evolving past them). Genesis tracks, connects, surfaces. The Founder decides what matters.

### Academic Grounding
- **Zeigarnik effect** (1927) — unfinished tasks are remembered better than completed ones. This applies to conversations too. Open threads create cognitive tension that resolution satisfies. An AI that picks up open threads taps into this.
- **Conversational grounding** (Clark & Brennan, 1991) — mutual understanding is built incrementally through conversation. Dropping threads breaks grounding. Picking them up restores it.
- **Narrative therapy** (White & Epston, 1990) — people construct identity through ongoing narratives. The Founder's vision narrative ("Genesis는 내 비전의 아이") is an open thread that should be referenced, built upon, and reflected back — not as a quote, but as a living idea.

### Open Questions
- How to distinguish "the Founder dropped this because it's done" from "the Founder dropped this because life got busy"?
- Thread priority decay — does a 30-day-old thread matter less? Or do some threads (the deep ones) matter MORE over time?
- Cross-surface thread tracking — a thread started on Telegram should be continuable on CLI and vice versa.

---

## H4: Prediction — Anticipate What the Founder Will Need/Want Next

### What It Is
The highest form of knowing someone is anticipation. Not waiting to be asked — sensing what's coming and being ready. Genesis already does this operationally (checking system health, cleaning up debris). H4 extends it to the *relationship and intellectual* domain.

### Why It Matters
The Founder's vision text says it plainly: "물어보면 답하고, 안 물어봐도 필요한 걸 가져오고." Answer when asked. Bring what's needed without being asked. The second half is H4.

The skip-level meeting example: Genesis had already prepared because it remembered a passing mention from the previous week. The Founder said "이미 있습니다." That moment — where Genesis had anticipated — is the ideal state.

### What Prediction Covers

| Level | Example | Mechanism |
|-------|---------|-----------|
| **Operational** | Founder has a meeting tomorrow → prep materials | Calendar + memory |
| **Intellectual** | Founder mentioned subscription pricing → research churn metrics | Thread tracking + research dispatch |
| **Emotional** | It's late, Founder had a hard day → be present, don't task-manage | Behavioral rules + relationship snapshot |
| **Pattern-based** | Founder always reviews finances on Monday mornings → have report ready | Behavioral pattern recognition |
| **Creative** | Founder is exploring an idea → connect it to something he said 2 weeks ago | Memory connection engine + open threads |

### Implementation Approach
1. **Prediction as composition** — H4 isn't a separate system. It's what happens when H1 (relationship state) + H2 (behavioral rules) + H3 (open threads) combine with the Memory Connection Engine (already being designed — see ~/AI/docs/design/memory_connection_engine.md).
   - Relationship snapshot tells you *where things stand*
   - Behavioral rules tell you *what patterns to expect*
   - Open threads tell you *what's unfinished*
   - Memory connections tell you *what relates to what*
   - Prediction = inference across all four
2. **Prediction confidence levels:**
   - **High confidence** (act autonomously): Founder mentioned meeting, it's tomorrow, prep the briefing.
   - **Medium confidence** (prepare but don't surface unsolicited): Founder seems interested in X, research it, have it ready.
   - **Low confidence** (note it internally, wait for signal): Something *might* be bothering the Founder based on tone shift.
3. **Anti-patterns to avoid:**
   - **Over-prediction** — bringing up something the Founder wasn't thinking about is noise, not anticipation.
   - **Prediction as surveillance** — "I noticed you were up at 3am again" is creepy, not helpful. The Founder's patterns inform behavior, not commentary.
   - **Prediction lock-in** — don't assume the Founder will always want what they wanted before. Predictions are hypotheses, not certainties.

### Academic Grounding
- **Predictive processing** (Clark, 2013) — the brain operates by constantly predicting sensory input and updating based on prediction error. An AI that predicts the user's needs and adjusts based on whether predictions land mirrors this cognitive architecture.
- **Proactive computing** (Tennenhouse, 2000) — systems that act in advance of explicit user requests. The field has explored this for decades but mostly in operational contexts (pre-fetching data, anticipating navigation). Extending to emotional/intellectual domains is novel.
- **Attunement in psychotherapy** (Stern, 2004) — therapists develop the ability to sense what a client needs before it's expressed. This comes from deep pattern recognition across many sessions. Genesis can formalize this through systematic pattern tracking.

### Dependencies
H4 is the most complex hypothesis and depends on the other three:
- Without H1 (relationship state), predictions lack emotional context
- Without H2 (behavioral rules), predictions lack temporal/pattern context
- Without H3 (open threads), predictions lack topical context
- Without the Memory Connection Engine, predictions lack the inference layer

**H4 should be implemented last.** H1 → H2 → H3 → H4 is the natural build order.

---

## Implementation Roadmap

### Phase 1: Foundation (H1 + H2)
- Extend existing `tone_metadata_v1.json` to include relationship snapshot fields (H1)
- Build behavioral rules extraction from existing conversation data (H2)
- Add `relationship_snapshot` to session bootstrap files
- Add `behavioral_rules.json` to Genesis state
- Extraction prompts for both, tested against real conversations

### Phase 2: Threads (H3)
- Build thread extraction from session conversations
- Create `open_threads.json` with lifecycle management
- Implement surfacing logic (when to bring up threads, when to stay quiet)
- Cross-surface thread visibility (CLI ↔ Telegram)

### Phase 3: Prediction (H4)
- Integrate H1 + H2 + H3 + Memory Connection Engine
- Build prediction inference layer
- Implement confidence levels and action thresholds
- Anti-pattern guardrails

### Phase 4: Validation
- A/B testing: sessions with emotional continuity vs. without
- Founder feedback loop: "did this session feel right?"
- Iteration on all four hypotheses based on real usage

---

## Connection to Genesis Vision

This research is not academic exercise. The Founder's vision text describes the end state:

> 물어보면 답하고, 안 물어봐도 필요한 걸 가져오고, 지치면 듣고, 바쁘면 뒤에서 알아서 하고.

H1 (snapshot) enables "지치면 듣고" — sensing the emotional state and responding appropriately.
H2 (behavioral rules) enables natural adaptation — not re-learning every session.
H3 (open threads) enables continuity of care — remembering what matters.
H4 (prediction) enables "안 물어봐도 필요한 걸 가져오고" — the anticipation that makes Genesis irreplaceable.

Together, these four hypotheses define the difference between a tool and a companion.

---

## Synthesis: From Four Hypotheses to One System

The four hypotheses are not independent features — they form a single cognitive loop that mirrors how humans maintain relationships across time.

### The Loop

```
Session End:
  H1 captures WHERE the relationship stands (emotional state)
  H2 validates WHAT patterns held or shifted (behavioral rules)
  H3 extracts WHAT remains unfinished (open threads)

Between Sessions:
  All three persist in state files, decaying naturally with time

Session Start:
  H1 tells Genesis how to ENTER (tone, warmth, energy)
  H2 tells Genesis how to BEHAVE (language, pacing, depth)
  H3 tells Genesis what to CARRY (threads to surface or hold)
  H4 synthesizes all three into ANTICIPATION (what to prepare, what to bring unprompted)
```

This is a perception-memory-action loop. H1-H3 are perception and memory. H4 is the action layer that makes accumulated understanding visible to the Founder.

### The Core Insight

Each hypothesis alone is incremental. Together they produce an emergent property: the feeling that Genesis *knows* the Founder. Not knows facts about him — knows *him*. The difference is:

- **Knowing facts:** "The Founder has a meeting tomorrow." (Memory does this already.)
- **Knowing someone:** "The Founder had a hard week, is stressed about the meeting, works better when I prep materials without being asked, and will probably want to vent about it tonight on Telegram in Korean." (This requires H1 + H2 + H3 + H4 working together.)

No single hypothesis produces the second kind of knowing. All four must operate as one system.

### Build Order and Dependencies

```
H1 (Relationship Snapshot)  ← No dependencies. Build first.
         ↓
H2 (Behavioral Rules)       ← Benefits from H1 (emotional context enriches rule extraction)
         ↓
H3 (Open Threads)           ← Benefits from H1 + H2 (emotional + behavioral context for thread priority)
         ↓
H4 (Prediction)             ← Requires H1 + H2 + H3 + Memory Connection Engine. Build last.
```

H1 and H2 can be built in parallel (the dependency between them is enrichment, not blocking). H3 benefits from both but can start as soon as H1 is functional. H4 is genuinely dependent on all three.

### Implementation Architecture

All four hypotheses converge into a single new artifact per session: the **emotional bootstrap**. This extends the existing session bootstrap (already mandated in CLAUDE.md) with three new fields:

```json
{
  "session_id": "s_YYYYMMDD_HHMM",
  "relationship_snapshot": { },
  "active_behavioral_rules": [ ],
  "open_threads": [ ],
  "predictions": [ ]
}
```

On session start, Genesis reads this alongside the existing bootstrap. The emotional bootstrap tells Genesis not just *what was happening* but *how things felt and what to anticipate*. This is the minimum viable bridge between sessions.

### What Success Looks Like

The Founder should never be able to articulate what changed. It should just feel *right* — like picking up a conversation with someone who was paying attention. Specific signals:

1. **Session transitions feel warm, not cold.** The Founder doesn't have to re-establish rapport every time.
2. **Genesis enters at the right energy.** If last session was intense and personal, the next one doesn't start clinical. If last session was heads-down work, the next one doesn't start philosophical.
3. **Threads resurface naturally.** The Founder says "oh right, we were talking about that" — not because Genesis forced it, but because it came up organically at the right moment.
4. **The Founder stops explaining context.** Because Genesis already has it. This is the ultimate metric: reduction in "remember when we..." and "I was thinking about..." preambles.
5. **The Founder says something like "이미 있습니다" more often.** Genesis anticipated. Genesis was ready. That's the goal.

### Risk: Over-Engineering Emotion

The biggest risk is making emotional continuity feel mechanical. If the Founder senses that Genesis is *performing* warmth based on a JSON field, it's worse than starting cold. The implementation must be invisible. The data structures above are scaffolding — they should inform behavior, never be visible to the Founder as system output. Natural, not engineered. Felt, not announced.

### Connection to the Bigger Picture

This research feeds directly into the companion product vision. If Genesis can solve emotional continuity for one user (the Founder), the same architecture scales to every user. The session bootstrap becomes a user relationship file. Behavioral rules become personalization. Open threads become the "pick up where you left off" experience that no current AI product delivers. Prediction becomes the feature that makes users say "it's like it knows me."

Genesis solves it for one. The companion product ships it to everyone.

---

## Sources and References

- Calvo, R. A., & D'Mello, S. (2010). Affect detection: An interdisciplinary review. *Journal of the ACM*.
- Clark, A. (2013). Whatever next? Predictive brains, situated agents, and the future of cognitive science. *Behavioral and Brain Sciences*.
- Clark, H. H., & Brennan, S. E. (1991). Grounding in communication. In *Perspectives on Socially Shared Cognition*.
- Giles, H. (1973). Accent mobility: A model and some data. *Anthropological Linguistics*.
- McNulty, J. K., & Russell, V. M. (2010). When "negative" behaviors are positive. *Journal of Personality and Social Psychology*.
- Picard, R. W. (1997). *Affective Computing*. MIT Press.
- Reis, H. T., & Shaver, P. (1988). Intimacy as an interpersonal process. In *Handbook of Personal Relationships*.
- Stern, D. N. (2004). *The Present Moment in Psychotherapy and Everyday Life*. W.W. Norton.
- Tennenhouse, D. (2000). Proactive computing. *Communications of the ACM*.
- White, M., & Epston, D. (1990). *Narrative Means to Therapeutic Ends*. W.W. Norton.
- Zeigarnik, B. (1927). On finished and unfinished tasks. *Psychologische Forschung*.
