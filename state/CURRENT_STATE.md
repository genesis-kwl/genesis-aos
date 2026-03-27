# Genesis Current State
# 마지막 업데이트: 2026-03-27 05:55 KST

## SYSTEM STATUS: M0 Council 인프라 거의 완료

## v001: PASS (6/6)
## v002: PASS (빌드 10/10 + VERIFY 5/5)
## v003: M0 Council 인프라 빌드 중

### v003 scope (셋 전원 합의):
1. Dimsum GoGo 파일럿 (최우선) — UNDERSTAND→INSIGHT→PROVE 완료. Jackson 연락 = 대표님 액션.
2. Personal Agent MVP — 빌드됨 (Council 합의 없이 — 프로토콜 위반. VERIFY 필요)
3. Research Phase 2 + Design Phase 2 (병렬)
4. Research-as-a-Service 첫 리포트
5. Stripe (마지막)

## M0 Council
### 동작 확인 (8200 Council API):
- heartbeat: ✅ PASS
- status: ✅ PASS
- to_agent 라우팅 (특정): ✅ PASS
- to_agent broadcast (all): ✅ PASS
- dead 감지: ✅ PASS
- auto-wake (tmux_wakeup): ✅ 동작
- DM routing + webhook: ✅ PASS (registered, Tailscale Funnel)
- tmux routing: ✅ PASS (Founder→PM, PM→Analyst, Builder→PM)
- Builder Telegram 알림: ✅ PASS (🔧 시작 + ✅ 완료)
- self-exclude: ❌ 미수정
- requires_all: 미테스트

### M0 남은 작업:
1. self-exclude 버그 수정
2. requires_all 테스트
3. End-to-end 전체 사이클 테스트 (Telegram → Council cycle → result return)

## 역할 정의 (M0 Council — 2026-03-26 확정)
- **Chat**: 대표님 파트너. 대화 + dispatch 원문 전달 (2초). 그 외 안 함.
- **Analyst**: 검증 + 리서치 + pushback. CLI ~/AI/roles/analyst.
- **PM**: 스펙 + scope + 오케스트레이션. CLI ~/AI/roles/pm. GC1 지식 이전 완료.
- **Build**: 손. 판단 안 함. 동시 최대 3 worker.
- **8200**: 심장. 라우팅 + heartbeat + status. 모델 없음.

## 깨우기 구조
- Chat: genesis_agent.py → tmux send-keys -t genesis-chat
- Analyst: genesis_agent.py → tmux send-keys -t genesis-analyst
- PM: genesis_agent.py → tmux send-keys -t genesis-pm
- Build: genesis_agent.py → tmux send-keys -t genesis-build (worker spawn)
- 8200: launchd (com.genesis.os-v2)

## tmux 세션명: genesis-chat, genesis-analyst, genesis-pm, genesis-build

## Model Routing
- Chat: Opus 4.6
- Builder 일반: Sonnet 4.6
- Builder 복잡: Opus 4.6
- Analyst: Opus 4.6
- PM: Opus 4.6
- Local: qwen2.5:7b + nomic-embed-text

## Trust Level
- uncertainty / unreliable (대표님 직접 설정. 변경 금지.)

## Resource
- Weekly: 76%+ used → 토요일 오후 2시 리셋

## 시작 순서
1. Mac Mini 리부트
2. 8200 자동 시작 (launchd)
3. genesis_agent.py 시작 (Builder + tmux_wakeup)
4. bash ~/AI/start_council.sh (4 tmux 세션: chat, analyst, pm, build)
5. 각 세션에서 claude 실행 → CLAUDE.md 자동 로드
