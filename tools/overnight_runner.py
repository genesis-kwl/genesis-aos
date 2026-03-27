#!/usr/bin/env python3
"""
Overnight Runner — Triggered at 11pm ET by launchd.
Runs: consolidation (unconsolidated sessions), Founder Model regeneration, morning briefing.
"""
import json
import logging
import subprocess
import sys
from datetime import datetime
from pathlib import Path

if "--help" in sys.argv or "-h" in sys.argv:
    print("Overnight Runner — Triggered at 11pm ET by launchd.")
    print("Runs: consolidation, Founder Model regeneration, relationship snapshot, morning briefing, version handoff.")
    print("Usage: python3 overnight_runner.py  (no args — runs all steps)")
    sys.exit(0)

ROOT = Path.home() / "AI"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "core"))

LOG = ROOT / "logs" / "overnight.log"
logging.basicConfig(
    format="%(asctime)s [overnight] %(levelname)s — %(message)s",
    level=logging.INFO,
    handlers=[logging.FileHandler(str(LOG)), logging.StreamHandler()],
)
log = logging.getLogger("overnight")

log.info("Overnight runner started")

# 1. Consolidation
log.info("Step 1: Memory consolidation")
try:
    result = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "memory_consolidation.py")],
        cwd=str(ROOT), capture_output=True, text=True, timeout=7200,
    )
    log.info(f"Consolidation done: {result.stdout.strip()[-100:]}")
except Exception as e:
    log.warning(f"Consolidation error: {e}")

# 2. Founder Model regeneration
log.info("Step 2: Founder Model regeneration")
try:
    from core.founder_model import model
    model.regenerate_from_memory()
    log.info("Founder Model regenerated")
except Exception as e:
    log.warning(f"Founder Model error: {e}")

# 3. Relationship snapshot
log.info("Step 3: Relationship snapshot")
try:
    from core.genesis_agent import write_relationship_snapshot
    write_relationship_snapshot()
    log.info("Relationship snapshot written")
except Exception as e:
    log.warning(f"Relationship snapshot error: {e}")

# 4. Morning briefing
log.info("Step 4: Morning briefing")
try:
    from core.genesis_agent import generate_morning_briefing
    generate_morning_briefing()
    log.info("Morning briefing generated")
except Exception as e:
    log.warning(f"Morning briefing error: {e}")

# 5. Version handoff
log.info("Step 5: Version handoff")
try:
    from core.version_handoff import generate
    generate()
    log.info("Version handoff generated")
except Exception as e:
    log.warning(f"Version handoff error: {e}")

log.info("Overnight runner complete")
