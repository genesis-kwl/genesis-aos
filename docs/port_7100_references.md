# Port 7100 References in ~/AI/

Audit date: 2026-03-26

Port 7100 was the old Genesis OS / Genesis Brain port, now replaced by port 8200. These references remain in the codebase. Log and stream entries are excluded (historical data, not actionable).

## Source Code
| File | Line | Context |
|------|------|---------|
| `core/genesis_os.py` | 4 | "A persistent FastAPI service on localhost:7100." |
| `core/genesis_os.py` | 39 | `uvicorn core.genesis_os:app --host 127.0.0.1 --port 7100` |
| `core/genesis_stream.py` | 9 | "API: Exposed through Genesis OS on port 7100 at /stream" |

## Documentation
| File | Line | Context |
|------|------|---------|
| `OS_ARCHITECTURE.md` | 60 | "Genesis OS (Python, localhost:7100) — infrastructure service" |
| `docs/telegram_group_isolation_design.md` | 209 | "## Genesis OS API Changes (localhost:7100)" |
| `docs/GENESIS_BOOK.md` | 729 | "A `/pillar-status` endpoint went live on Genesis OS, port 7100." |
| `docs/adr/ADR-004-autonomous-operating-model.md` | 11 | "Brain's routing layer (localhost:7100)" |
| `docs/adr/ADR-006_GENESIS_BRAIN_ARCHITECTURE.md` | 9 | "Genesis OS on localhost:7100 becomes the brain." |

## Notes
- ADR files and GENESIS_BOOK.md are historical records — may not need updating.
- `core/genesis_os.py` and `core/genesis_stream.py` are operational code — should be updated to 8200.
- `OS_ARCHITECTURE.md` and `telegram_group_isolation_design.md` are active docs — should be updated.
