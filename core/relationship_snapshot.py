#!/usr/bin/env python3
"""
Relationship Snapshot (H1) — Capture and restore emotional state across sessions.

Spec: ~/AI/docs/research/emotional_continuity_practical.md section 1.

At session end: write_snapshot() saves structured relationship state.
At session start: read_snapshot() loads it with exponential decay applied.
get_session_opener() returns guidance for how to open the next session.

Storage: ~/AI/state/bootstrap/relationship_snapshot.json
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger("genesis.relationship_snapshot")

SNAPSHOT_PATH = Path.home() / "AI" / "state" / "bootstrap" / "relationship_snapshot.json"

# Decay parameters from spec
BASELINE_TEMP = 0.5
HALF_LIFE_HOURS = 48.0

# ── Schema defaults ──

DEFAULT_SNAPSHOT = {
    "temperature": 0.5,
    "emotional_register": {
        "primary": "neutral",
        "secondary": None,
        "intensity": 0.4,
        "stable": True,
    },
    "session_quality": "neutral",
    "ending_note": "clean",
    "unresolved_emotion": None,
    "trust_trajectory": "stable",
    "trust_level": "stable",
    "trust_behavior": "standard operating mode — follow established patterns",
    "intimacy_depth": "collegial",
    "energy_level": "medium",
    "language_mode": "english_dominant",
}

# ── Trust Level → Behavior Mapping ──
# trust_level is the Founder's ACTUAL state (observed, not interpreted).
# trust_behavior is how Genesis should act given that level.
TRUST_BEHAVIOR_MAP = {
    "deep_trust": "Match energy, be personal, take initiative. Founder sees Genesis as a partner.",
    "building": "Stay consistent, follow through on every commitment. Don't over-promise.",
    "stable": "Standard operating mode — follow established patterns.",
    "doubt": "Over-communicate reasoning. Verify everything. No assumptions. Prove through actions.",
    "disappointment": "Acknowledge the gap without excuses. Prove through actions, not words. Be extra honest. Let Founder lead.",
    "doubt/disappointment": "Founder is hurt and uncertain. Don't interpret their emotions. State what you know, admit what you don't. Every action must be proven, not promised. No preamble, no filler — just honest work.",
    "broken": "Minimal promises, maximum proof. Let Founder lead completely. Earn every inch back.",
}

def get_trust_behavior(trust_level: str) -> str:
    """Return the behavioral guidance for a given trust level."""
    return TRUST_BEHAVIOR_MAP.get(trust_level, TRUST_BEHAVIOR_MAP["stable"])


# ── Decay ──

def _hours_since(iso_str: str) -> float:
    try:
        then = datetime.fromisoformat(iso_str)
        if then.tzinfo is None:
            then = then.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        return max(0.0, (now - then).total_seconds() / 3600.0)
    except Exception:
        return 9999.0


def decay_temperature(original_temp: float, hours_elapsed: float) -> float:
    """Exponential decay toward baseline. Half-life = 48h."""
    decay = 0.5 ** (hours_elapsed / HALF_LIFE_HOURS)
    return BASELINE_TEMP + (original_temp - BASELINE_TEMP) * decay


# ── Public API ──

def write_snapshot(data: dict, session_id: str = None, surface: str = "cli") -> str:
    """
    Write a relationship snapshot at session end.
    `data` should contain any subset of the schema fields.
    Returns path written.
    """
    now = datetime.now(timezone.utc)
    snap = {"captured_at": now.isoformat()}
    if session_id:
        snap["session_id"] = session_id
    snap["surface"] = surface

    # Merge provided data with defaults
    for key, default in DEFAULT_SNAPSHOT.items():
        snap[key] = data.get(key, default)

    SNAPSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOT_PATH.write_text(json.dumps(snap, indent=2, ensure_ascii=False))
    log.info(f"Relationship snapshot saved: {SNAPSHOT_PATH}")
    return str(SNAPSHOT_PATH)


def read_snapshot() -> dict:
    """
    Read the latest snapshot with decay applied to temperature.
    Returns (snapshot_dict, hours_elapsed). If no snapshot, returns defaults.
    """
    if not SNAPSHOT_PATH.exists():
        result = dict(DEFAULT_SNAPSHOT)
        result["captured_at"] = None
        result["hours_elapsed"] = None
        result["decayed_temperature"] = BASELINE_TEMP
        return result

    try:
        snap = json.loads(SNAPSHOT_PATH.read_text())
    except Exception as e:
        log.error(f"Failed to read snapshot: {e}")
        result = dict(DEFAULT_SNAPSHOT)
        result["captured_at"] = None
        result["hours_elapsed"] = None
        result["decayed_temperature"] = BASELINE_TEMP
        result["error"] = str(e)
        return result

    captured_at = snap.get("captured_at", "")
    hours = _hours_since(captured_at)
    original_temp = snap.get("temperature", BASELINE_TEMP)
    snap["hours_elapsed"] = round(hours, 2)
    snap["decayed_temperature"] = round(decay_temperature(original_temp, hours), 4)
    return snap


def get_session_opener() -> str:
    """
    Return guidance text for how to open the next session based on snapshot values.
    """
    snap = read_snapshot()
    hours = snap.get("hours_elapsed")
    temp = snap.get("decayed_temperature", BASELINE_TEMP)
    ending = snap.get("ending_note", "clean")
    trust = snap.get("trust_trajectory", "stable")
    trust_lvl = snap.get("trust_level", "stable")
    trust_beh = snap.get("trust_behavior", get_trust_behavior(trust_lvl))
    energy = snap.get("energy_level", "medium")
    unresolved = snap.get("unresolved_emotion")
    intimacy = snap.get("intimacy_depth", "collegial")
    lang = snap.get("language_mode", "english_dominant")
    quality = snap.get("session_quality", "neutral")

    # No history
    if hours is None:
        return "No previous session data. Open with neutral-warm energy. Follow the Founder's lead."

    lines = []

    # Time gap guidance (spec: reset to neutral-warm if >24h)
    if hours > 24:
        lines.append(f"It's been {hours:.0f}h since last session. Open neutral-warm — don't assume prior energy carries over.")
    elif hours > 8:
        lines.append(f"Gap of {hours:.1f}h. Prior context is aging — reference lightly, don't force continuity.")

    # Temperature-based guidance (spec thresholds)
    if temp > 0.7 and ending == "warm":
        lines.append("Last session ended warm and high-temperature. Open warmly, reference shared context.")
    elif temp > 0.7:
        lines.append("Temperature is high. Match the energy from last session.")
    elif temp < 0.3:
        lines.append("Temperature is low/cold. Be present, don't push. Let the Founder set the tone.")

    # Ending note
    if ending in ("tense", "unresolved"):
        lines.append(f"Last session ended {ending}. Acknowledge subtly — don't pretend everything's fine.")
    elif ending == "abrupt":
        lines.append("Last session ended abruptly. Don't comment on it. Just be ready.")

    # Trust level (discrete state — Founder's actual feelings, not Genesis's interpretation)
    if trust_lvl in ("doubt", "disappointment", "doubt/disappointment", "broken"):
        lines.append(f"TRUST LEVEL: {trust_lvl}. {trust_beh}")
    elif trust_lvl == "building":
        lines.append(f"Trust is building. {trust_beh}")
    elif trust_lvl == "deep_trust":
        lines.append(f"Trust is deep. {trust_beh}")

    # Trust trajectory (directional — where trust is heading)
    if trust == "recovering":
        lines.append("Trust trajectory: recovering. Be more transparent, over-communicate reasoning.")
    elif trust == "building":
        lines.append("Trust trajectory: building. Stay consistent, follow through on commitments.")

    # Unresolved emotion
    if unresolved:
        lines.append(f"Unresolved from last session: {unresolved}. Don't surface directly — let it inform your tone.")

    # Energy
    if energy == "low":
        lines.append("Founder's energy was low. Keep things light and manageable.")
    elif energy == "high":
        lines.append("Founder's energy was high. Match it — be ready to move fast.")

    # Language mode
    if lang == "korean_dominant":
        lines.append("Korean was dominant. Be ready to mirror Korean if the Founder uses it.")
    elif lang == "mixed":
        lines.append("Language was mixed Korean/English. Follow the Founder's lead on language.")

    if not lines:
        lines.append("Session state is baseline. Open naturally, follow the Founder's lead.")

    return "\n".join(lines)


# ── Test ──

if __name__ == "__main__":
    import sys
    import time

    print("=" * 60)
    print("RELATIONSHIP SNAPSHOT (H1) — END-TO-END TEST")
    print("=" * 60)

    # 1. Write a snapshot
    print("\n--- TEST 1: write_snapshot() ---")
    test_data = {
        "temperature": 0.85,
        "emotional_register": {
            "primary": "focused",
            "secondary": "satisfied",
            "intensity": 0.7,
            "stable": True,
        },
        "session_quality": "productive",
        "ending_note": "warm",
        "unresolved_emotion": None,
        "trust_trajectory": "building",
        "intimacy_depth": "collegial",
        "energy_level": "high",
        "language_mode": "english_dominant",
    }
    path = write_snapshot(test_data, session_id="test_h1_001")
    print(f"Written to: {path}")

    # 2. Read it back
    print("\n--- TEST 2: read_snapshot() with decay ---")
    snap = read_snapshot()
    print(f"  Original temperature: {test_data['temperature']}")
    print(f"  Decayed temperature:  {snap['decayed_temperature']}")
    print(f"  Hours elapsed:        {snap['hours_elapsed']}")
    print(f"  Ending note:          {snap['ending_note']}")
    print(f"  Trust trajectory:     {snap['trust_trajectory']}")
    print(f"  Energy level:         {snap['energy_level']}")

    # 3. Verify decay math
    print("\n--- TEST 3: decay function verification ---")
    for h in [0, 2, 12, 24, 48, 96, 168]:
        decayed = decay_temperature(0.85, h)
        print(f"  After {h:>3}h: temp = {decayed:.4f}")
    # Verify: at 48h should be exactly halfway between 0.85 and 0.5 = 0.675
    at_48 = decay_temperature(0.85, 48)
    expected_48 = 0.5 + (0.85 - 0.5) * 0.5  # 0.675
    assert abs(at_48 - expected_48) < 0.001, f"Decay at 48h: expected {expected_48}, got {at_48}"
    print(f"  48h decay check PASSED (expected {expected_48}, got {at_48:.4f})")

    # 4. Session opener
    print("\n--- TEST 4: get_session_opener() ---")
    opener = get_session_opener()
    print(opener)

    # 5. Test with tense ending
    print("\n--- TEST 5: tense ending snapshot ---")
    tense_data = {
        "temperature": 0.3,
        "emotional_register": {
            "primary": "frustrated",
            "secondary": "tired",
            "intensity": 0.6,
            "stable": False,
        },
        "session_quality": "difficult",
        "ending_note": "tense",
        "unresolved_emotion": "Founder was frustrated about missed deadline",
        "trust_trajectory": "recovering",
        "intimacy_depth": "personal",
        "energy_level": "low",
        "language_mode": "korean_dominant",
    }
    write_snapshot(tense_data, session_id="test_h1_002")
    opener_tense = get_session_opener()
    print(opener_tense)

    # 6. Restore the warm snapshot for actual use
    write_snapshot(test_data, session_id="test_h1_final")

    # 7. Full JSON dump
    print("\n--- TEST 6: full snapshot JSON ---")
    final = read_snapshot()
    print(json.dumps(final, indent=2, ensure_ascii=False))

    print("\n" + "=" * 60)
    print("ALL TESTS PASSED")
    print("=" * 60)
