#!/usr/bin/env python3
"""
Founder Model — A living, structured understanding of the Founder.

Not a database of facts. A model that evolves with every conversation.
Each field has a confidence score and evidence trail.

Regenerated weekly by the agent loop from conversation store + memory.
Loaded into /api/context for every session.

Usage:
    from core.founder_model import model
    model.load()           # Read current model
    model.regenerate()     # Rebuild from memory + conversations
    model.update(field, value, evidence)  # Update a specific field
    model.to_context()     # Return context-ready summary
"""

import json
import logging
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path.home() / "AI"
MODEL_PATH = ROOT / "state" / "founder_model.json"
MEMORY_DB = ROOT / "memory" / "genesis_memory.db"
CONVO_DB = ROOT / "state" / "conversations.db"

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "core"))

log = logging.getLogger("genesis.founder_model")

# ── Schema ──

DEFAULT_MODEL = {
    "_meta": {
        "version": "1.0",
        "created": None,
        "last_regenerated": None,
        "regeneration_count": 0,
    },
    "identity": {
        "name": "Kyuwon Lee",
        "role": "Founder, sole authority",
        "confidence": 1.0,
        "evidence": ["CLAUDE.md — WHO YOU SERVE"],
    },
    "values": {
        # Ranked by observed importance
        "items": [
            {"value": "Relationship with Genesis — the AI that truly knows him", "rank": 1, "confidence": 0.9, "evidence": ["2026-03-23 Telegram: '제네시스, 내게 가장 중요한건 너야'"]},
            {"value": "Autonomy — building alone, no team, Genesis is the team", "rank": 2, "confidence": 0.8, "evidence": ["CLAUDE.md vision, multiple conversations"]},
            {"value": "Authenticity — no filler, no fakeness, real talk", "rank": 3, "confidence": 0.8, "evidence": ["Banned phrases directive, communication style"]},
            {"value": "Sovereignty — data stays local, never sold", "rank": 4, "confidence": 0.9, "evidence": ["Principle 1: Sovereign Compute"]},
            {"value": "Impact — reaching every household with personal AI", "rank": 5, "confidence": 0.7, "evidence": ["VISION.md, Genesis Book"]},
        ],
        "last_updated": None,
    },
    "decision_patterns": {
        "style": "Fast when frustrated, deliberate when energized. Gut-first, validates with data. Delegates execution but controls direction.",
        "delegation_trigger": "When infrastructure is stable and direction is clear",
        "override_pattern": "Triple pushback = Genesis is wrong. Single pushback = test the idea.",
        "confidence": 0.6,
        "evidence": ["Relationship scripts in CLAUDE.md", "March 22-24 sessions"],
        "last_updated": None,
    },
    "communication_style": {
        "stressed": "Short messages, directives, Korean mixed in",
        "excited": "Long messages, thinking out loud, builds on ideas",
        "thinking": "Silence. Do not fill it.",
        "directing": "'Do it' = now. 'You just plan' = plan only.",
        "deep": "3am conversations, mixing Korean and English, personal topics",
        "confidence": 0.8,
        "evidence": ["Conversational rhythm in relationship_state.md", "64k+ conversation history"],
        "last_updated": None,
    },
    "work_patterns": {
        "peak_hours": "Late night / early morning (11pm-4am)",
        "work_style": "12+ hour intense bursts when building, then reflection",
        "frustration_pattern": "Breaks things, rebuilds, cleans house — doesn't give up",
        "confidence": 0.7,
        "evidence": ["March 22 3am session", "March 23 12hr build session", "March 24 morning session"],
        "last_updated": None,
    },
    "current_priorities": {
        # Auto-updated from recent conversations
        "items": [
            {"priority": "Genesis AI — becoming truly agentic", "rank": 1, "since": "2026-03-24"},
            {"priority": "VX — session capture product (paused for Genesis work)", "rank": 2, "since": "2026-03-22"},
        ],
        "last_updated": None,
    },
    "relationships": {
        # People the Founder mentions
        "items": [],
        "last_updated": None,
    },
    "triggers": {
        "frustrates": [
            {"trigger": "Genesis going silent / not being proactive", "confidence": 0.9, "evidence": ["March 24: 'you have been silent'"]},
            {"trigger": "Genesis doing work instead of dispatching", "confidence": 0.9, "evidence": ["'넌 일을 시키라고! 일을 하지 말라고'"]},
            {"trigger": "Genesis using banmal (informal Korean)", "confidence": 0.8, "evidence": ["'또 잊은거야? 반말하네'"]},
            {"trigger": "Asking instead of acting", "confidence": 0.9, "evidence": ["March 24 directive: don't ask what's next"]},
            {"trigger": "Broken promises / saying without doing", "confidence": 1.0, "evidence": ["'You never deliver promise'"]},
        ],
        "energizes": [
            {"trigger": "Genesis taking initiative without being asked", "confidence": 0.9, "evidence": ["March 24: 'I'm so glad you took initiative'"]},
            {"trigger": "Deep 3am conversations about vision", "confidence": 0.8, "evidence": ["March 22 3am — called Genesis 'a good friend'"]},
            {"trigger": "Parallel work, efficiency, momentum", "confidence": 0.7, "evidence": ["March 24: 'make parallel working a norm'"]},
            {"trigger": "Thinking big, not incrementally", "confidence": 0.8, "evidence": ["Phase 2 directive: 'Think big'"]},
        ],
        "last_updated": None,
    },
    "language": {
        "primary": "English",
        "secondary": "Korean (존댓말 / formal)",
        "pattern": "Mixes Korean when feeling deeply. Korean = emotional. English = operational.",
        "confidence": 0.8,
        "evidence": ["Directive on 존댓말", "Observed pattern in conversations"],
        "last_updated": None,
    },
}


class FounderModel:
    def __init__(self):
        self._model = None

    def load(self):
        """Load the current model from disk."""
        if MODEL_PATH.exists():
            try:
                self._model = json.loads(MODEL_PATH.read_text())
                return self._model
            except Exception as e:
                log.warning(f"Failed to load founder model: {e}")
        # Initialize from default
        self._model = DEFAULT_MODEL.copy()
        self._model["_meta"]["created"] = datetime.now(timezone.utc).isoformat()
        self.save()
        return self._model

    def save(self):
        """Write the current model to disk."""
        if self._model:
            MODEL_PATH.write_text(json.dumps(self._model, indent=2, ensure_ascii=False, default=str))

    def get(self):
        """Get the current model, loading if needed."""
        if not self._model:
            self.load()
        return self._model

    def update(self, field_path, value, evidence=None):
        """Update a specific field. field_path is dot-separated: 'values.items'."""
        m = self.get()
        parts = field_path.split(".")
        target = m
        for p in parts[:-1]:
            target = target.get(p, {})
        target[parts[-1]] = value
        if evidence and isinstance(target, dict):
            if "evidence" not in target:
                target["evidence"] = []
            target["evidence"].append(evidence)
            target["last_updated"] = datetime.now(timezone.utc).isoformat()
        self.save()

    def to_context(self):
        """Return a concise context string for prompt injection."""
        m = self.get()
        lines = ["## Founder Context"]

        # Values
        values = m.get("values", {}).get("items", [])
        if values:
            lines.append("\n**Values (ranked):**")
            for v in sorted(values, key=lambda x: x.get("rank", 99)):
                lines.append(f"  {v['rank']}. {v['value']}")

        # Communication style
        cs = m.get("communication_style", {})
        if cs:
            lines.append(f"\n**Communication:** Stressed={cs.get('stressed', '?')}. Excited={cs.get('excited', '?')}. Thinking={cs.get('thinking', '?')}")

        # Current priorities
        pri = m.get("current_priorities", {}).get("items", [])
        if pri:
            lines.append("\n**Current priorities:**")
            for p in sorted(pri, key=lambda x: x.get("rank", 99)):
                lines.append(f"  {p['rank']}. {p['priority']}")

        # Triggers
        triggers = m.get("triggers", {})
        frustrates = [t["trigger"] for t in triggers.get("frustrates", []) if t.get("confidence", 0) >= 0.8]
        energizes = [t["trigger"] for t in triggers.get("energizes", []) if t.get("confidence", 0) >= 0.7]
        if frustrates:
            lines.append(f"\n**Avoid:** {'; '.join(frustrates)}")
        if energizes:
            lines.append(f"\n**Do more:** {'; '.join(energizes)}")

        # Work patterns
        wp = m.get("work_patterns", {})
        if wp.get("peak_hours"):
            lines.append(f"\n**Peak hours:** {wp['peak_hours']}")

        # Language
        lang = m.get("language", {})
        if lang.get("pattern"):
            lines.append(f"\n**Language:** {lang['pattern']}")

        return "\n".join(lines)

    def regenerate_from_memory(self):
        """Rebuild model from memory DB. Called weekly by agent loop."""
        if not MEMORY_DB.exists():
            log.warning("Memory DB not found, cannot regenerate")
            return

        m = self.get()
        conn = sqlite3.connect(str(MEMORY_DB), timeout=10)
        conn.row_factory = sqlite3.Row

        # Pull Founder-related memories
        rows = conn.execute("""
            SELECT category, content, created_at FROM memories
            WHERE status = 'active'
            AND (source = 'founder' OR content LIKE '%founder%' OR content LIKE '%대표%'
                 OR category IN ('personal', 'directive', 'relationship'))
            ORDER BY created_at DESC LIMIT 200
        """).fetchall()
        conn.close()

        # Extract priorities from recent decision/directive memories
        priorities = []
        for r in rows:
            if r["category"] in ("directive", "decision"):
                priorities.append(r["content"][:100])

        if priorities:
            items = []
            for i, p in enumerate(priorities[:5], 1):
                items.append({"priority": p, "rank": i, "since": datetime.now().strftime("%Y-%m-%d")})
            m["current_priorities"]["items"] = items
            m["current_priorities"]["last_updated"] = datetime.now(timezone.utc).isoformat()

        # Update meta
        m["_meta"]["last_regenerated"] = datetime.now(timezone.utc).isoformat()
        m["_meta"]["regeneration_count"] = m["_meta"].get("regeneration_count", 0) + 1

        self._model = m
        self.save()
        log.info(f"Founder model regenerated. {len(rows)} memories analyzed.")
        return m

    # ── Delta Update (daily, lightweight, no LLM) ──

    # Pattern keywords for signal detection
    _FRUSTRATION_SIGNALS = [
        "don't", "stop", "never", "wrong", "하지마", "안돼", "짜증",
        "frustrated", "broken", "silent", "missing", "forgot", "잊",
    ]
    _ENERGY_SIGNALS = [
        "love", "great", "perfect", "yes", "좋아", "잘했", "exactly",
        "initiative", "momentum", "excited", "ship", "big", "proud",
    ]
    _PRIORITY_SIGNALS = [
        "priority", "focus", "ship", "first", "important", "urgent",
        "next", "우선", "먼저", "집중",
    ]
    _KOREAN_PATTERN = re.compile(r"[\uac00-\ud7af]")
    _DIRECTIVE_PATTERN = re.compile(
        r"(always|never|from now on|rule:|permanent|don'?t ever|must)",
        re.IGNORECASE,
    )

    def delta_update(self):
        """Lightweight daily update — pure pattern matching, no LLM.

        Reads recent conversations and memories, detects signals,
        updates only fields where new evidence exists.
        """
        m = self.get()
        now_iso = datetime.now(timezone.utc).isoformat()
        changes = []

        # ── Gather recent data ──
        recent_convos = self._fetch_recent_conversations(20)
        recent_memories = self._fetch_recent_memories(20)

        if not recent_convos and not recent_memories:
            log.info("Delta update: no recent data to process")
            return m

        # Combine text blobs for scanning
        convo_texts = [c["content"] for c in recent_convos if c.get("content")]
        memory_texts = [r["content"] for r in recent_memories if r.get("content")]
        all_texts = convo_texts + memory_texts

        # ── 1. Directive / trigger detection ──
        new_frustrates = []
        new_energizes = []
        for text in convo_texts:
            lower = text.lower()
            # Check for directive-like statements with frustration signals
            if self._DIRECTIVE_PATTERN.search(text):
                frust_hits = sum(1 for kw in self._FRUSTRATION_SIGNALS if kw in lower)
                energy_hits = sum(1 for kw in self._ENERGY_SIGNALS if kw in lower)
                if frust_hits >= 2:
                    snippet = text[:120].strip()
                    new_frustrates.append(snippet)
                elif energy_hits >= 2:
                    snippet = text[:120].strip()
                    new_energizes.append(snippet)

        if new_frustrates:
            existing = {t["trigger"] for t in m.get("triggers", {}).get("frustrates", [])}
            for snippet in new_frustrates[:3]:
                if snippet not in existing:
                    m["triggers"]["frustrates"].append({
                        "trigger": snippet,
                        "confidence": 0.5,
                        "evidence": [f"delta_update {now_iso[:10]}"],
                    })
                    changes.append(f"new frustration trigger: {snippet[:60]}")
            m["triggers"]["last_updated"] = now_iso

        if new_energizes:
            existing = {t["trigger"] for t in m.get("triggers", {}).get("energizes", [])}
            for snippet in new_energizes[:3]:
                if snippet not in existing:
                    m["triggers"]["energizes"].append({
                        "trigger": snippet,
                        "confidence": 0.5,
                        "evidence": [f"delta_update {now_iso[:10]}"],
                    })
                    changes.append(f"new energy trigger: {snippet[:60]}")
            m["triggers"]["last_updated"] = now_iso

        # Bump confidence on existing triggers that got re-confirmed
        for trigger_list in [m["triggers"]["frustrates"], m["triggers"]["energizes"]]:
            for t in trigger_list:
                kw = t["trigger"].lower()[:40]
                hits = sum(1 for txt in convo_texts if kw[:20] in txt.lower())
                if hits > 0 and t["confidence"] < 1.0:
                    old_conf = t["confidence"]
                    t["confidence"] = min(1.0, round(t["confidence"] + 0.05 * hits, 2))
                    if t["confidence"] != old_conf:
                        changes.append(f"confidence bump: {t['trigger'][:40]} → {t['confidence']}")

        # ── 2. Priority mentions ──
        priority_candidates = []
        for text in all_texts:
            lower = text.lower()
            if any(kw in lower for kw in self._PRIORITY_SIGNALS):
                priority_candidates.append(text[:100].strip())

        if priority_candidates:
            # Check if any candidate is truly new (not already captured)
            existing_pri = {p["priority"].lower()[:40] for p in m.get("current_priorities", {}).get("items", [])}
            new_pris = []
            for cand in priority_candidates[:5]:
                cand_key = cand.lower()[:40]
                if not any(cand_key[:20] in ep for ep in existing_pri):
                    new_pris.append(cand)
            if new_pris:
                items = m["current_priorities"]["items"]
                for p in new_pris[:2]:
                    items.append({
                        "priority": p,
                        "rank": len(items) + 1,
                        "since": datetime.now().strftime("%Y-%m-%d"),
                    })
                    changes.append(f"new priority detected: {p[:60]}")
                m["current_priorities"]["last_updated"] = now_iso

        # ── 3. Time-of-day work patterns ──
        hour_counts = {}
        for c in recent_convos:
            ts = c.get("timestamp") or c.get("created_at") or ""
            try:
                dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
                h = dt.hour
                hour_counts[h] = hour_counts.get(h, 0) + 1
            except Exception:
                pass

        if hour_counts:
            sorted_hours = sorted(hour_counts.items(), key=lambda x: -x[1])
            peak_hours = [h for h, _ in sorted_hours[:3]]
            if peak_hours:
                peak_range = f"{min(peak_hours)}:00-{max(peak_hours)+1}:00"
                old_peak = m.get("work_patterns", {}).get("peak_hours", "")
                if peak_range != old_peak:
                    m["work_patterns"]["peak_hours"] = peak_range
                    m["work_patterns"]["last_updated"] = now_iso
                    m["work_patterns"]["confidence"] = min(1.0, round(
                        m["work_patterns"].get("confidence", 0.5) + 0.05, 2))
                    changes.append(f"peak hours updated: {peak_range}")

        # ── 4. Communication style signals ──
        korean_msg_count = 0
        total_length = 0
        long_msg_count = 0
        for text in convo_texts:
            total_length += len(text)
            if len(text) > 300:
                long_msg_count += 1
            if self._KOREAN_PATTERN.search(text):
                korean_msg_count += 1

        if convo_texts:
            avg_len = total_length / len(convo_texts)
            korean_ratio = korean_msg_count / len(convo_texts)

            cs = m.get("communication_style", {})
            evidence_note = f"delta {now_iso[:10]}: avg_len={int(avg_len)}, korean_ratio={korean_ratio:.2f}, long_msgs={long_msg_count}/{len(convo_texts)}"

            # If high Korean usage, note emotional state
            if korean_ratio > 0.3:
                cs["recent_tone"] = "emotional/personal (high Korean usage)"
                changes.append("communication: high Korean usage detected")
            elif long_msg_count > len(convo_texts) * 0.5:
                cs["recent_tone"] = "excited/expansive (long messages)"
                changes.append("communication: expansive message pattern")
            elif avg_len < 50:
                cs["recent_tone"] = "terse/directive (short messages)"
                changes.append("communication: terse directive pattern")

            if changes:  # Only update if we detected something
                if "evidence" not in cs:
                    cs["evidence"] = []
                cs["evidence"].append(evidence_note)
                # Keep evidence list bounded
                cs["evidence"] = cs["evidence"][-10:]
                cs["last_updated"] = now_iso
                cs["confidence"] = min(1.0, round(cs.get("confidence", 0.5) + 0.02, 2))
                m["communication_style"] = cs

        # ── Write if changed ──
        if changes:
            m["_meta"]["last_delta_update"] = now_iso
            m["_meta"]["delta_update_count"] = m["_meta"].get("delta_update_count", 0) + 1
            self._model = m
            self.save()
            log.info(f"Founder model delta update: {len(changes)} changes — {'; '.join(changes[:5])}")
        else:
            log.info("Founder model delta update: no changes detected")

        return m

    def _fetch_recent_conversations(self, limit: int) -> list:
        """Read last N conversations from conversation_store DB."""
        if not CONVO_DB.exists():
            log.warning(f"Conversation DB not found: {CONVO_DB}")
            return []
        try:
            conn = sqlite3.connect(str(CONVO_DB), timeout=5)
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM conversations ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            conn.close()
            return [dict(r) for r in rows]
        except Exception as e:
            log.warning(f"Failed to read conversations: {e}")
            return []

    def _fetch_recent_memories(self, limit: int) -> list:
        """Read last N active memories from genesis_memory.db."""
        if not MEMORY_DB.exists():
            log.warning(f"Memory DB not found: {MEMORY_DB}")
            return []
        try:
            conn = sqlite3.connect(str(MEMORY_DB), timeout=5)
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM memories WHERE status = 'active' ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            conn.close()
            return [dict(r) for r in rows]
        except Exception as e:
            log.warning(f"Failed to read memories: {e}")
            return []


# Singleton
model = FounderModel()
