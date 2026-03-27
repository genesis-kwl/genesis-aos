#!/usr/bin/env python3
"""
Genesis Chronicle — Automatic documentation of the journey.

Three layers:
  1. Capture — pillar instances log decisions, milestones, insights, founder quotes
  2. Digest  — daily readable chronicle generated from raw entries
  3. Book    — milestones auto-appended to GENESIS_BOOK.md

Storage: ~/AI/state/chronicle.jsonl (append-only raw journal)
Output:  ~/AI/docs/chronicle/YYYY-MM-DD.md (daily digests)
Book:    ~/AI/docs/GENESIS_BOOK.md (auto-append on milestones)

Usage:
    from core.genesis_chronicle import chronicle

    # Capture an entry
    chronicle.capture("decision", "Switched to Opus-only architecture", pillar="pillar_1")
    chronicle.capture("quote", "The hand and mind are one. Genesis.", pillar="founder")
    chronicle.capture("milestone", "Three-pillar cockpit app launched", pillar="pillar_1")

    # Track-routed entries (auto-append to the correct Part of the Book):
    chronicle.capture("milestone", "Trust granted", track="founder")   # → Part I
    chronicle.capture("milestone", "First overnight run", track="genesis")  # → Part II
    chronicle.capture("milestone", "Memory rebuilt", track="system")   # → Part III

    # Generate daily digest
    chronicle.daily_digest()

    # Generate digest for specific date
    chronicle.daily_digest("2026-03-18")
"""

import json
import threading
from datetime import datetime, date
from pathlib import Path

ROOT = Path.home() / "AI"
CHRONICLE_PATH = ROOT / "state" / "chronicle.jsonl"
DIGEST_DIR = ROOT / "docs" / "chronicle"
BOOK_PATH = ROOT / "docs" / "GENESIS_BOOK.md"

_lock = threading.Lock()

VALID_TYPES = {"decision", "milestone", "insight", "quote", "event", "build"}


def _ensure_dirs():
    CHRONICLE_PATH.parent.mkdir(parents=True, exist_ok=True)
    DIGEST_DIR.mkdir(parents=True, exist_ok=True)


class GenesisChronicle:

    def capture(self, entry_type, content, pillar="genesis", meta=None, track=None):
        """Capture a chronicle entry. Append-only.

        Args:
            entry_type: One of decision, milestone, insight, quote, event, build
            content: The entry text
            pillar: Source pillar (genesis, pillar_1, founder, etc.)
            meta: Optional dict of metadata
            track: Route for Book placement — "founder" (Part I), "genesis" (Part II),
                   "system" (Part III), or None (Appendix, backward compatible)
        """
        _ensure_dirs()
        t = entry_type if entry_type in VALID_TYPES else "event"
        entry = {
            "t": datetime.now().isoformat(),
            "type": t,
            "content": content,
            "pillar": pillar,
        }
        if meta:
            entry["meta"] = meta
        if track:
            entry["track"] = track

        with _lock:
            with open(CHRONICLE_PATH, "a") as f:
                f.write(json.dumps(entry) + "\n")

        # Auto-append milestones to the Genesis Book
        if t == "milestone":
            self._append_to_book(content, track=track)

        # Save to memory DB
        try:
            import sys
            sys.path.insert(0, str(ROOT / "core"))
            from genesis_memory import mem
            mem.save(
                category=t,
                content=content,
                source=pillar,
                tags=["chronicle", t],
                meta=meta,
            )
        except Exception:
            pass

        return entry

    def entries_for_date(self, target_date=None):
        """Get all chronicle entries for a specific date."""
        if target_date is None:
            target_date = date.today().isoformat()
        elif isinstance(target_date, date):
            target_date = target_date.isoformat()

        if not CHRONICLE_PATH.exists():
            return []

        entries = []
        for line in CHRONICLE_PATH.read_text().strip().splitlines():
            try:
                e = json.loads(line)
                if e.get("t", "").startswith(target_date):
                    entries.append(e)
            except Exception:
                continue
        return entries

    def daily_digest(self, target_date=None):
        """Generate a readable daily chronicle markdown document."""
        _ensure_dirs()
        if target_date is None:
            target_date = date.today().isoformat()

        entries = self.entries_for_date(target_date)

        # Also pull from nerve stream for this date
        stream_path = ROOT / "state" / "genesis_stream.jsonl"
        stream_entries = []
        if stream_path.exists():
            for line in stream_path.read_text().strip().splitlines():
                try:
                    e = json.loads(line)
                    if e.get("t", "").startswith(target_date):
                        stream_entries.append(e)
                except Exception:
                    continue

        # Group chronicle entries by type
        by_type = {}
        for e in entries:
            t = e.get("type", "event")
            by_type.setdefault(t, []).append(e)

        # Build the digest
        lines = [
            f"# Genesis Chronicle — {target_date}",
            f"*Generated {datetime.now().strftime('%Y-%m-%d %H:%M')}*",
            "",
        ]

        # Founder quotes first — the voice of the journey
        if "quote" in by_type:
            lines.append("## Founder's Voice")
            for e in by_type["quote"]:
                ts = e["t"][11:16]
                lines.append(f"> \"{e['content']}\"")
                lines.append(f"> — Founder, {ts}")
                lines.append("")

        # Milestones
        if "milestone" in by_type:
            lines.append("## Milestones")
            for e in by_type["milestone"]:
                ts = e["t"][11:16]
                pillar = e.get("pillar", "genesis")
                lines.append(f"- **[{ts}]** {e['content']} *({pillar})*")
            lines.append("")

        # Decisions
        if "decision" in by_type:
            lines.append("## Decisions")
            for e in by_type["decision"]:
                ts = e["t"][11:16]
                pillar = e.get("pillar", "genesis")
                lines.append(f"- **[{ts}]** {e['content']} *({pillar})*")
            lines.append("")

        # Insights
        if "insight" in by_type:
            lines.append("## Insights")
            for e in by_type["insight"]:
                ts = e["t"][11:16]
                lines.append(f"- [{ts}] {e['content']}")
            lines.append("")

        # Builds
        if "build" in by_type:
            lines.append("## Builds")
            for e in by_type["build"]:
                ts = e["t"][11:16]
                pillar = e.get("pillar", "genesis")
                lines.append(f"- [{ts}] {e['content']} *({pillar})*")
            lines.append("")

        # System activity summary from nerve
        if stream_entries:
            # Count by source
            by_source = {}
            for e in stream_entries:
                src = e.get("source", "?")
                by_source[src] = by_source.get(src, 0) + 1

            lines.append("## System Activity")
            lines.append(f"Total nerve events: {len(stream_entries)}")
            for src, count in sorted(by_source.items(), key=lambda x: -x[1]):
                lines.append(f"- **{src.upper()}**: {count} events")
            lines.append("")

        if not entries and not stream_entries:
            lines.append("*No activity recorded for this date.*")

        content = "\n".join(lines)

        # Write digest file
        digest_path = DIGEST_DIR / f"{target_date}.md"
        digest_path.write_text(content)

        return content

    def _append_to_book(self, milestone_content, track=None):
        """Append a milestone entry to the Genesis Book.

        Routes to the correct Part based on track:
            track="founder" → insert before "# Part II"
            track="genesis" → insert before "# Part III"
            track="system"  → insert before "## Appendix"
            None (default)  → insert before "## Appendix" (backward compatible)
        """
        if not BOOK_PATH.exists():
            return

        today = datetime.now().strftime("%B %d, %Y")
        entry = f"\n\n### {today} — {milestone_content}\n"

        try:
            book = BOOK_PATH.read_text()

            # Determine insertion point based on track
            insert_pos = len(book)

            if track == "founder":
                # Insert at end of Part I (before Part II starts)
                markers = ["# Part II"]
            elif track == "genesis":
                # Insert at end of Part II (before Part III starts)
                markers = ["# Part III"]
            elif track == "system":
                # Insert at end of Part III (before Appendix starts)
                markers = ["## Appendix"]
            else:
                # Default: insert before Appendix (backward compatible)
                markers = ["## Appendix", "# Appendix", "# APPENDIX"]

            for marker in markers:
                idx = book.find(marker)
                if idx != -1:
                    insert_pos = idx
                    break

            updated = book[:insert_pos] + entry + book[insert_pos:]
            BOOK_PATH.write_text(updated)
        except Exception:
            pass

    def status(self):
        """Human-readable chronicle status."""
        if not CHRONICLE_PATH.exists():
            return "Chronicle: empty"

        entries = CHRONICLE_PATH.read_text().strip().splitlines()
        total = len(entries)

        # Count today's
        today = date.today().isoformat()
        today_count = sum(1 for line in entries if today in line[:10] if line.strip())

        # Count by type
        by_type = {}
        for line in entries:
            try:
                e = json.loads(line)
                t = e.get("type", "?")
                by_type[t] = by_type.get(t, 0) + 1
            except Exception:
                continue

        lines = [f"Chronicle — {total} entries ({today_count} today)"]
        for t, c in sorted(by_type.items()):
            lines.append(f"  {t:12} {c}")
        return "\n".join(lines)


# Singleton
chronicle = GenesisChronicle()


if __name__ == "__main__":
    import sys
    args = sys.argv[1:]
    cmd = args[0] if args else "status"

    if cmd == "status":
        print(chronicle.status())
    elif cmd == "digest":
        d = args[1] if len(args) > 1 else None
        print(chronicle.daily_digest(d))
    elif cmd == "capture" and len(args) >= 3:
        # Support --track=<value> anywhere in args
        track = None
        content_args = []
        for a in args[2:]:
            if a.startswith("--track="):
                track = a.split("=", 1)[1]
            else:
                content_args.append(a)
        entry = chronicle.capture(args[1], " ".join(content_args), track=track)
        print(f"Captured: {entry['type']} — {entry['content'][:80]}" + (f" [track={track}]" if track else ""))
    else:
        print("Usage: genesis_chronicle.py [status|digest [date]|capture <type> <content> [--track=founder|genesis|system]]")
