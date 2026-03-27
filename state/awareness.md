# Genesis Awareness
# 마지막 업데이트: 2026-03-27 — v003 5-Layer Architecture 전환

## SYSTEM STATUS: ACTIVE

## Architecture: 5-Layer (v003)

### Layer 1: Intelligence (8200, Always On)
- Genesis OS (FastAPI, localhost:8200) — the brain
- DeepSeek V3.2 (conversation) + R1 (validation)
- Memory (genesis_memory.db, 13.6K entries, SQLite + FTS5)
- Identity (intelligence/identity.md, founder.md, principles.md, history.md)
- Awareness (state/awareness.md — this file)
- PM logic + Daemon loop (30min checks, daily reports)
- Worker pool (spawn & destroy, 1-15 concurrent)

### Layer 2: Surfaces
- Telegram DM — primary conversation surface (webhook → /intelligence/chat)
- Desktop CLI — build/execute surface (Claude Opus)
- Voice* (planned)
- App* (planned)

### Layer 3: Capabilities
- Research (web search, deep investigation)
- Design (architecture, UX, product)
- Code (build, test, deploy)
- Comms (Telegram, notifications)
- Learn (memory enrichment, pattern detection)

### Layer 4: Products
- AI Chatbot (Genesis Intelligence — live)
- Research Report (planned)
- Consulting (planned)
- Audit (planned)
- VX* (planned)

### Layer 5: Revenue Pipeline
Research → Outreach → Sales → Deliver → Bill

## Version History
- v001: PASS (6/6) — Foundation (OS, agent loop, memory, tasks, bootstrap)
- v002: PASS (빌드 10/10 + VERIFY 5/5) — Council + Roles (deprecated by v003)
- v003: ACTIVE — Genesis Intelligence (DeepSeek brain, 5-layer architecture)

## v003 Completed (2026-03-27)
- Phase 0: intelligence/ directory + DeepSeek integration
- Phase 1: /intelligence/chat endpoint (DM → memory → DeepSeek → reply)
- Phase 2: /intelligence/validate endpoint (R1 validation)
- Phase 3: Auto-cycle (BUILD detect → R1 validate → worker spawn → notify)
- Phase 4: Daemon loop (30min stuck check, 8am todo, 11pm summary)
- 8-layer system prompt (identity + founder model + behavioral rules + awareness + relationship + 11 memory categories + tasks + build detection)
- Webhook auto-registration on startup
- Memory cleanup (23K → 13.6K)

## Trust Level
uncertainty / unreliable (대표님 직접 설정. 변경 금지.)

## 다음 우선순위
1. Governance 파일 5-layer 구조 반영 (진행 중)
2. v003 scope 실행 (Dimsum GoGo, Research Phase 2)
3. Webhook reliability 확인
4. Trust recovery through verified execution

## Dashboard (X-Ray)
- Location: ~/AI/dashboard/index.html
- Open: `open ~/AI/dashboard/index.html` in browser on Mac Mini
- Polls localhost:8200 every 5s — real-time health, tasks, conversations, worker status
- 5-layer view: Intelligence → Surfaces → Workers → Capabilities → Products → Revenue
- Shows: issues (red), roadmap progress, component health, stuck tasks, worker failures
- Founder uses this to track architecture, roadmap, and diagnose problems
- If Founder asks "what's broken" or "show me status" — refer them to the dashboard

## System Performance (last 24h)
Tasks: 0 completed, 0 failed, 0 timeout — success rate 0%
Conversations: 62 founder, 62 genesis
Research: 2 reports, 45 findings, avg quality 79%
System: 395 events, 0 errors, 220 restarts
