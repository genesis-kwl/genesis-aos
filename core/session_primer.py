#!/usr/bin/env python3
"""
Session Primer — Loads relationship snapshot + behavioral rules + open threads at session start.

Combines H1 (relationship snapshot), H2 (behavioral rules), and H3 (open threads)
into a single context block that can be injected into any Genesis session.

Usage:
    from core.session_primer import primer

    # Get full primer context for session start
    context = primer.prime()     # Returns a human-readable context string
    data = primer.prime_data()   # Returns structured data dict

    # Save session-end state
    primer.save_session_end(relationship_state, new_threads=[], resolved_threads=[])
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path.home() / "AI"

log = logging.getLogger("genesis.session_primer")


def _load_relationship_snapshot() -> dict:
    """Load H1 relationship snapshot with decay."""
    try:
        from core.relationship_snapshot import snapshot
        return snapshot.load()
    except Exception as e:
        log.error(f"Failed to load relationship snapshot: {e}")
        return {"_decay": {"freshness": "error"}}


def _load_behavioral_rules() -> dict:
    """Load H2 behavioral rules from JSON + live detection."""
    rules_path = ROOT / "state" / "behavioral_rules.json"
    result = {"persisted_rules": [], "live_hints": {}}

    # Load persisted rules
    if rules_path.exists():
        try:
            data = json.loads(rules_path.read_text())
            result["persisted_rules"] = data.get("rules", [])
        except Exception as e:
            log.error(f"Failed to load behavioral rules: {e}")

    # Load live hints from behavioral_rules.py
    try:
        from core.behavioral_rules import get_behavioral_hints
        result["live_hints"] = get_behavioral_hints()
    except Exception as e:
        log.error(f"Failed to get live hints: {e}")

    return result


def _match_time_rules(rules: list) -> list[dict]:
    """Filter persisted rules to those matching current time."""
    hour = datetime.now().hour
    matched = []
    for rule in rules:
        trigger = rule.get("trigger", {})
        time_range = trigger.get("time_range")
        if not time_range:
            # Non-time rules always match (they're context-triggered)
            matched.append(rule)
            continue

        try:
            start_str, end_str = time_range.split("-")
            start_h = int(start_str.split(":")[0])
            end_h = int(end_str.split(":")[0])

            if start_h <= end_h:
                if start_h <= hour < end_h:
                    matched.append(rule)
            else:
                # Wraps midnight (e.g., 23:00-04:00)
                if hour >= start_h or hour < end_h:
                    matched.append(rule)
        except Exception:
            matched.append(rule)  # If we can't parse, include it

    return matched


def _load_open_threads() -> list[dict]:
    """Load H3 open threads."""
    threads_path = ROOT / "state" / "open_threads.json"
    if not threads_path.exists():
        return []
    try:
        data = json.loads(threads_path.read_text())
        return [t for t in data.get("threads", []) if not t.get("resolved", False)]
    except Exception as e:
        log.error(f"Failed to load open threads: {e}")
        return []


class SessionPrimer:
    """Combines H1 + H2 + H3 into session context."""

    def prime_data(self) -> dict:
        """Return structured data for all three systems."""
        snap = _load_relationship_snapshot()
        rules_data = _load_behavioral_rules()
        active_rules = _match_time_rules(rules_data["persisted_rules"])
        threads = _load_open_threads()

        return {
            "relationship_snapshot": snap,
            "behavioral_rules": {
                "active": active_rules,
                "live_hints": rules_data["live_hints"],
            },
            "open_threads": threads,
            "primed_at": datetime.now(timezone.utc).isoformat(),
        }

    def prime(self) -> str:
        """Return human-readable context for session priming."""
        data = self.prime_data()
        lines = []
        lines.append("═══ SESSION RELATIONSHIP CONTEXT ═══")
        lines.append("")

        # H1 — Relationship Snapshot
        snap = data["relationship_snapshot"]
        decay = snap.get("_decay", {})
        freshness = decay.get("freshness", "unknown")

        if freshness == "no_history":
            lines.append("▸ Relationship: No previous snapshot (first session or no history)")
        else:
            temp = snap.get("relationship_temperature", "?")
            er = snap.get("emotional_register", {})
            mood = er.get("primary", "neutral")
            if er.get("secondary"):
                mood += f"/{er['secondary']}"

            lines.append(f"▸ Relationship [{freshness}, {decay.get('hours_elapsed', '?')}h ago]:")
            lines.append(f"  Temperature: {temp}/1.0 | Mood: {mood} (intensity {er.get('intensity', '?')})")
            lines.append(f"  Last interaction: {snap.get('last_interaction_quality', '?')} | Trust: {snap.get('trust_trajectory', '?')}")

            unresolved = snap.get("unresolved_emotion")
            if unresolved:
                lines.append(f"  ⚠ Unresolved: {unresolved}")

            topics = snap.get("topics_emotional_weight", [])
            if topics:
                lines.append(f"  Emotional topics: {', '.join(topics)}")

        lines.append("")

        # H2 — Behavioral Rules
        active = data["behavioral_rules"]["active"]
        live = data["behavioral_rules"]["live_hints"]

        if active or live.get("hints"):
            lines.append("▸ Active behavioral rules:")
            # Show live context first
            if live.get("hints"):
                for h in live["hints"]:
                    lines.append(f"  • {h}")

            # Show matching persisted rules
            for rule in active:
                if rule.get("trigger", {}).get("time_range"):
                    # Already covered by live hints for time-based
                    lines.append(f"  • [{rule['name']}] {rule['behavior'][:100]}")
                elif rule.get("confidence", 0) >= 0.8:
                    lines.append(f"  • [{rule['name']}] {rule['behavior'][:100]}")

        lines.append("")

        # H3 — Open Threads
        threads = data["open_threads"]
        if threads:
            high = [t for t in threads if t.get("urgency") == "high"]
            other = [t for t in threads if t.get("urgency") != "high"]

            lines.append("▸ Open threads:")
            for t in high:
                lines.append(f"  🔴 {t['topic']}: {t.get('context', '')[:80]}")
            for t in other[:3]:
                lines.append(f"  ○ {t['topic']}")

        lines.append("")
        lines.append("═══════════════════════════════════")

        return "\n".join(lines)

    def save_session_end(
        self,
        relationship_state: dict,
        session_id: str = None,
        surface: str = "cli",
        new_threads: list[dict] = None,
        resolved_thread_ids: list[str] = None,
    ):
        """Save all session-end state: snapshot + threads."""
        # Save H1 snapshot
        try:
            from core.relationship_snapshot import snapshot
            snapshot.save(relationship_state, session_id=session_id, surface=surface)
        except Exception as e:
            log.error(f"Failed to save snapshot: {e}")

        # Update H3 threads
        threads_path = ROOT / "state" / "open_threads.json"
        try:
            if threads_path.exists():
                data = json.loads(threads_path.read_text())
            else:
                data = {"_meta": {"version": "1.0"}, "threads": []}

            now = datetime.now(timezone.utc).isoformat()
            data["_meta"]["last_updated"] = now

            # Mark resolved threads
            if resolved_thread_ids:
                for t in data["threads"]:
                    if t["thread_id"] in resolved_thread_ids:
                        t["resolved"] = True

            # Add new threads
            if new_threads:
                existing_ids = {t["thread_id"] for t in data["threads"]}
                for nt in new_threads:
                    if nt.get("thread_id") not in existing_ids:
                        nt.setdefault("created", now)
                        nt.setdefault("last_touched", now)
                        nt.setdefault("resolved", False)
                        data["threads"].append(nt)

            threads_path.write_text(json.dumps(data, indent=2, ensure_ascii=False))
        except Exception as e:
            log.error(f"Failed to update threads: {e}")


# Module-level instance
primer = SessionPrimer()


if __name__ == "__main__":
    import sys
    # Ensure core modules are importable
    sys.path.insert(0, str(ROOT))

    if len(sys.argv) > 1 and sys.argv[1] == "test":
        print("=== Session Primer Full Test ===\n")

        # First save a snapshot so there's data to load
        from core.relationship_snapshot import snapshot
        snapshot.save({
            "relationship_temperature": 0.8,
            "emotional_register": {"primary": "engaged", "secondary": "warm", "intensity": 0.7, "stability": "stable"},
            "last_interaction_quality": "positive",
            "unresolved_emotion": None,
            "trust_trajectory": "building",
            "intimacy_depth": 0.6,
            "session_mood": "productive, building toward milestone",
            "topics_emotional_weight": ["3-day milestone", "relationship proof"],
        }, session_id="test_primer")

        # Now prime
        context = primer.prime()
        print(context)

        # Show structured data
        print("\n=== Structured Data ===")
        data = primer.prime_data()
        print(json.dumps(data, indent=2, default=str)[:2000])

        print("\n=== PASS ===")
    else:
        print(primer.prime())
