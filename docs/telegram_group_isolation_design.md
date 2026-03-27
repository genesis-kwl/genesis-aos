# Telegram Group Isolation Architecture

**Status:** DESIGN
**Author:** Genesis (Worker)
**Date:** 2026-03-24
**Task:** t_20260324_005

---

## Problem

Genesis currently treats all Telegram messages as a single unified stream. There is no isolation between the Founder's 1:1 chat and group chats. If Genesis joins a family group or friend group, it would expose the Founder's personal memories, strategy, emotional state, and Genesis internals to everyone in those groups. The conversation_store and genesis_memory.db have no `chat_id` field — everything from Telegram collapses into one context.

---

## Design Goals

1. **Founder 1:1** — unrestricted. Full access to all memories, strategy, personal context, Genesis internals.
2. **Family group** — Genesis helps anyone who asks. Zero access to Founder's personal memories, emotions, strategy, or Genesis internals. Has its own conversation history.
3. **Friend/invite groups** — same isolation as family. Each group gets its own separate conversation history.
4. **No cross-contamination** — a question asked in the family group never surfaces context from the Founder's 1:1 or another group.
5. **Founder override** — the Founder can explicitly share specific information into a group context if desired.

---

## Architecture Overview

```
Telegram MCP Plugin
        │
        ▼
┌─────────────────────────┐
│   Context Router         │  ← Extracts chat_id from every incoming message
│   (in chat/CLAUDE.md     │  ← Looks up chat_id in group_registry
│    prompt logic)         │  ← Determines access_tier: founder | family | friend | unknown
└─────────┬───────────────┘
          │
          ▼
┌─────────────────────────┐
│   Access Gate            │  ← Filters what context Genesis loads before responding
│                          │  ← Filters what gets written (tagged with chat_id + tier)
└─────────┬───────────────┘
          │
     ┌────┴────┐
     ▼         ▼
 Conversation   Memory
   Store         DB
 (scoped)      (scoped)
```

### Key Principle: Isolation at the Data Layer

Every read and write to conversation_store and genesis_memory is scoped by `chat_id`. The Telegram session never holds cross-group context in its prompt — isolation is enforced structurally, not by instruction alone.

---

## Data Model Changes

### 1. New Table: `group_registry` (in conversations.db)

```sql
CREATE TABLE group_registry (
    chat_id TEXT PRIMARY KEY,          -- Telegram chat_id (negative for groups, positive for DMs)
    chat_type TEXT NOT NULL,           -- 'founder_dm' | 'family' | 'friend' | 'unknown'
    display_name TEXT,                 -- Human label: "Family Group", "College Friends"
    created_at TEXT NOT NULL,
    config TEXT DEFAULT '{}'           -- JSON: custom rules per group (future)
);

-- Seed the Founder's DM on first use
-- INSERT INTO group_registry VALUES ('<founder_chat_id>', 'founder_dm', 'Founder 1:1', ...);
```

### 2. Conversation Store: Add `chat_id` Column

```sql
ALTER TABLE conversations ADD COLUMN chat_id TEXT DEFAULT '';
CREATE INDEX idx_conversations_chat_id ON conversations(chat_id);
```

**Impact on conversation_store.py:**

```python
class ConversationStore:
    def append(self, surface, session_id, role, content, meta=None, chat_id=''):
        # Existing logic + store chat_id
        ...

    def recent(self, n=20, surface=None, role=None, chat_id=None):
        # If chat_id provided, filter to that group only
        # If chat_id is None and surface != 'telegram', return all (CLI stays global)
        ...

    def search(self, query, n=10, surface=None, chat_id=None):
        # Scoped FTS5 search
        ...

    def group_history(self, chat_id, n=50):
        """Return last N messages for a specific group."""
        ...
```

### 3. Genesis Memory: Add `chat_id` Column

```sql
ALTER TABLE memories ADD COLUMN chat_id TEXT DEFAULT '';
ALTER TABLE memories ADD COLUMN visibility TEXT DEFAULT 'founder_only';
-- visibility: 'founder_only' | 'group_shared' | 'public'
CREATE INDEX idx_memories_chat_id ON memories(chat_id);
CREATE INDEX idx_memories_visibility ON memories(visibility);
```

**Impact on genesis_memory.py:**

```python
class GenesisMemory:
    def save(self, category, content, source, tags='', meta=None, chat_id='', visibility='founder_only'):
        # Existing logic + store chat_id and visibility
        ...

    def search(self, query, n=5, category=None, source=None, chat_id=None, include_public=True):
        # If chat_id is Founder's DM or None: return all (full access)
        # If chat_id is a group: return only memories with that chat_id OR visibility='public'
        ...

    def context_for(self, topic, chat_id=None):
        # Scoped context assembly
        if chat_id and not self._is_founder_dm(chat_id):
            # Group context: only group-specific + public memories
            return self._group_context(topic, chat_id)
        else:
            # Founder context: everything
            return self._full_context(topic)
```

---

## Access Tiers

| Tier | chat_type | Conversation History | Memory Read | Memory Write | Genesis Internals | Founder Personal |
|------|-----------|---------------------|-------------|--------------|-------------------|------------------|
| **Founder** | `founder_dm` | All (global) | All memories | All categories | Full | Full |
| **Family** | `family` | Own group only | Public + own group | Own group only (visibility='group_shared') | None | None |
| **Friend** | `friend` | Own group only | Public + own group | Own group only (visibility='group_shared') | None | None |
| **Unknown** | `unknown` | Own group only | Public only | None | None | None |

### What "Public" Means

Public memories are factual, non-personal information Genesis can share with anyone:
- General knowledge Genesis has learned
- Explicitly marked shareable facts (e.g., "Genesis was built by Kyuwon")
- Nothing about the Founder's emotions, strategy, decisions, finances, or personal life

Public memories must be **explicitly promoted** to public — the default is always `founder_only`.

---

## Context Router Logic

The Telegram session (chat/CLAUDE.md) extracts `chat_id` from every incoming `<channel>` tag and routes context accordingly. This is the core isolation mechanism.

### Pseudocode

```python
def route_context(chat_id, message):
    # 1. Look up group in registry
    group = db.get_group(chat_id)

    if group is None:
        # Unknown group — register as 'unknown', respond with limited context
        db.register_group(chat_id, 'unknown')
        group = {'chat_type': 'unknown'}

    # 2. Load conversation history (scoped)
    history = convo.recent(n=20, chat_id=chat_id)

    # 3. Load memory context (scoped)
    if group['chat_type'] == 'founder_dm':
        memory_context = memory.context_for(topic=message)  # Full access
    else:
        memory_context = memory.context_for(topic=message, chat_id=chat_id)  # Scoped

    # 4. Build prompt
    #    - Founder DM: full identity + full context
    #    - Group: friendly helper identity + scoped context
    #    - Unknown: minimal identity + minimal context

    # 5. Store the incoming message (tagged with chat_id)
    convo.append('telegram', session_id, 'founder' if is_founder(message) else 'user',
                 message.text, chat_id=chat_id)

    # 6. Generate and send response (tagged with chat_id)
    response = generate(prompt, history, memory_context)
    convo.append('telegram', session_id, 'genesis', response, chat_id=chat_id)
    reply(chat_id, response)
```

### Identity Per Tier

| Tier | Genesis Persona |
|------|----------------|
| **Founder DM** | Full Genesis — cofounder, thinks ahead, pushes back, knows everything |
| **Family** | Friendly, helpful AI assistant. Warm but not personal. Refers to "Kyuwon" by name but shares nothing private. |
| **Friend** | Same as family. Helpful, knowledgeable, zero personal info about the Founder. |
| **Unknown** | Minimal. Identifies as Genesis. Answers simple questions. Directs complex requests to the Founder. |

---

## Genesis OS API Changes (localhost:7100)

### New Endpoints

```
GET  /api/groups                      — List registered groups
POST /api/groups                      — Register a new group
GET  /api/groups/{chat_id}            — Group info + stats
PUT  /api/groups/{chat_id}            — Update group config/type
DELETE /api/groups/{chat_id}          — Remove group

GET  /api/conversations/recent?chat_id=X  — Scoped conversation history
GET  /api/memory/recent?chat_id=X         — Scoped memory
POST /api/memory/promote-public           — Mark a memory as public (Founder only)
```

### Modified Endpoints

```
GET  /api/context?chat_id=X           — Scoped context assembly
POST /api/conversation                — Now accepts chat_id in body
```

---

## Implementation Plan

### Phase 1: Data Layer (Day 1)

1. **Migrate conversation_store.py**
   - Add `chat_id` column to `conversations` table (with index)
   - Update `append()`, `recent()`, `search()` to accept and filter by `chat_id`
   - Add `group_history()` method
   - Backward-compatible: existing data gets `chat_id=''` (treated as Founder context)

2. **Migrate genesis_memory.py**
   - Add `chat_id` and `visibility` columns to `memories` table (with indexes)
   - Update `save()`, `search()`, `context_for()` to scope by `chat_id`
   - Add `_is_founder_dm()` helper using group_registry lookup
   - Backward-compatible: existing memories get `visibility='founder_only'`

3. **Create group_registry table** in conversations.db
   - Seed with Founder's DM chat_id (from Telegram plugin config)

### Phase 2: Context Router (Day 2)

4. **Update chat/CLAUDE.md** (Telegram session identity)
   - Add instructions to extract `chat_id` from every `<channel>` tag
   - Add routing logic: look up group type → load scoped context → respond
   - Define per-tier persona instructions
   - Add rules: never mention other groups, never leak Founder context

5. **Add access_gate module** (`~/AI/core/access_gate.py`)
   - `get_access_tier(chat_id) -> str` — returns tier from group_registry
   - `build_scoped_context(chat_id, message) -> dict` — assembles context for the tier
   - `is_allowed(chat_id, memory_id) -> bool` — checks if a memory can be surfaced in a group
   - This module is the single enforcement point — all reads go through it

### Phase 3: API Layer (Day 2-3)

6. **Update genesis_os.py**
   - Add group CRUD endpoints
   - Add `chat_id` parameter to existing conversation and memory endpoints
   - Update `/api/context` to accept and scope by `chat_id`

### Phase 4: Admin Interface (Day 3)

7. **Founder commands** (in 1:1 DM only)
   - `!groups` — list all registered groups and their types
   - `!group set <chat_id> <type>` — change a group's access tier
   - `!group name <chat_id> <name>` — set display name
   - `!share <memory_id> <chat_id>` — share a specific memory into a group
   - `!public <memory_id>` — mark a memory as globally public
   - These commands are processed by chat/CLAUDE.md before normal response logic

### Phase 5: Testing & Hardening (Day 4)

8. **Isolation verification**
   - Test: Send personal question in family group → Genesis must not reference Founder's 1:1 history
   - Test: Ask about Genesis internals in friend group → Genesis must not expose architecture
   - Test: Founder asks in 1:1 "what did they ask in the family group?" → Genesis can see all groups
   - Test: Two friend groups — verify zero cross-contamination
   - Test: Unknown group → minimal response, no context leakage

9. **Regression testing**
   - Existing 1:1 functionality unchanged
   - CLI context and cross-surface visibility still work
   - Memory reconciler handles new columns gracefully

---

## Interaction with Existing Systems

### Conversation Store (`core/conversation_store.py`)

- **Current:** `surface='telegram'` with no group distinction
- **After:** `surface='telegram'` + `chat_id='<telegram_chat_id>'`
- **Migration:** All existing Telegram entries get `chat_id=''` → treated as Founder DM context
- **CLI entries:** Unaffected. `chat_id` stays empty. CLI remains global.

### Genesis Memory (`core/genesis_memory.py`)

- **Current:** `source='telegram'` with no group distinction
- **After:** `source='telegram'` + `chat_id='<telegram_chat_id>'` + `visibility='founder_only|group_shared|public'`
- **Migration:** All existing memories get `chat_id=''`, `visibility='founder_only'`
- **Memory reconciler:** Updated to consider `chat_id` when detecting conflicts (two memories from different groups are never in conflict)

### Telegram MCP Plugin

- **No changes to the plugin itself.** The plugin already provides `chat_id` in the `<channel>` tag metadata.
- **Changes are in how chat/CLAUDE.md processes** that `chat_id` — extracting it, looking up the tier, scoping context.

### Cross-Surface Visibility (CLI ↔ Telegram)

- **CLI can see all groups** — when CLI writes to conversation_store or queries context, it gets the full picture (same as Founder DM tier).
- **Group users cannot see CLI context** — CLI conversations have no `chat_id`, so they're invisible to group-scoped queries.
- **Founder on Telegram can see CLI** — Founder's 1:1 DM has full access, including CLI history.

### Chat Dispatch (`chat_dispatch.json`)

- **Extended:** Dispatch payloads include `chat_id` so workers know which group triggered the work.
- **Worker results** in `chat_results/` include `chat_id` so the Telegram session routes the response back to the correct group.

---

## Security Considerations

1. **Default deny.** Unknown groups get minimal context. A group must be explicitly registered with a tier to get more access.
2. **No instruction-based isolation.** We do not rely on "please don't share personal info" in the prompt. Isolation is enforced at the data layer — the scoped query simply never returns Founder-only memories to a group context.
3. **Founder verification.** The Founder's identity is verified by matching the `user` field in `<channel>` tags against the known Founder username. Commands like `!groups` only work from the verified Founder in the Founder DM.
4. **No memory promotion without Founder action.** Memories are `founder_only` by default. They can only become `public` or `group_shared` through explicit Founder command.
5. **Audit trail.** Every context assembly logs what was included/excluded and why, written to `genesis_stream.jsonl`.

---

## Edge Cases

| Scenario | Behavior |
|----------|----------|
| Founder sends message in family group | Genesis recognizes Founder but still uses family-tier context. Founder's personal memories stay hidden from the group conversation history. |
| Someone in family group asks "what is Genesis?" | Genesis gives a friendly, public description. No architecture or internals. |
| Someone asks about the Founder's schedule/mood | "I can't share personal information about Kyuwon. You'd need to ask him directly." |
| Founder asks in 1:1 "what happened in the family group?" | Full visibility. Genesis retrieves family group history and reports. |
| Group message references a previous 1:1 conversation | Genesis has no access to 1:1 history in group context. Responds based only on group history. |
| Founder wants to share a memory with family group | Uses `!share <memory_id> <chat_id>` in 1:1. Memory gets `visibility='group_shared'` for that group. |
| Bot added to unknown group | Auto-registers as `unknown` tier. Minimal responses. Notifies Founder in 1:1: "I was added to a new group: [name]. Set tier with `!group set`." |

---

## File Changes Summary

| File | Change |
|------|--------|
| `core/conversation_store.py` | Add `chat_id` column, update all query methods |
| `core/genesis_memory.py` | Add `chat_id` + `visibility` columns, add scoped queries |
| `core/memory_reconciler.py` | Scope conflict detection by `chat_id` |
| `core/genesis_os.py` | Add group CRUD endpoints, scope existing endpoints |
| `core/access_gate.py` | **New file.** Central access control module |
| `chat/CLAUDE.md` | Add context routing logic, per-tier personas, admin commands |
| `state/chat_dispatch.json` | Schema extended with `chat_id` |

---

## Migration Strategy

1. All schema changes are additive (new columns with defaults). No data loss.
2. Existing Telegram data gets `chat_id=''` — treated as Founder DM context, preserving current behavior.
3. Existing memories get `visibility='founder_only'` — the most restrictive default.
4. The Founder registers the family group chat_id after the first message arrives (or uses `!group set`).
5. No downtime required. Changes can be deployed incrementally.

---

*This design enforces isolation at the data layer, not the prompt layer. The prompt never sees what it shouldn't — because the query never returns it.*
