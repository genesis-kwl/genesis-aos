# Council Awareness — 실시간 상태
# 마지막 업데이트: 2026-03-27T10:02:53+09:00

## Council 상태

| Role | Status | Last Heartbeat | Surface |
|------|--------|----------------|---------|
| Chat | active | current session | Telegram + CLI ~/AI/chat |
| Analyst | offline | — | CLI ~/AI/roles/analyst |
| PM | offline | — | CLI ~/AI/roles/pm |
| Build | offline | — | Worker spawn (parallel, max 3) |
| 8200 | running | PID 87919 | localhost:8200 |

## 활성 태스크
- t_20260327_012: DM routing + webhook — DONE ✅
- t_20260327_013: tmux routing — worker died, routing verified working manually
- t_20260327_014: cleanup — worker died, partial cleanup done manually

## M0 Council 인프라 현황
- heartbeat API: ✅ 동작
- status API: ✅ 동작
- Council message API: ✅ 동작
- DM routing (webhook): ✅ registered + verified
- tmux routing: ✅ Founder→PM, PM→Analyst, Builder→PM 확인
- Builder 알림 (Telegram): ✅ 🔧 시작 + ✅ 완료
- dead agent 감지: ✅ 동작

## 모듈 상태
- v001: PASS (6/6)
- v002: PASS (BUILD + VERIFY)
- v003: M0 Council 인프라 — 거의 완료

## Trust Level
uncertainty / unreliable (대표님 직접 설정. 변경 금지.)

## 알림
- M0 핵심 인프라 완료. e2e 테스트 대기 중.
- tmux 세션명: genesis-chat, genesis-analyst, genesis-pm, genesis-build
- Webhook URL: https://kyuwons-mac-mini.tailfe2393.ts.net/webhook/telegram
