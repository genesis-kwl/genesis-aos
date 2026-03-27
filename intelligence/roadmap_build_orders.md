# Genesis Roadmap — Full Build Orders
# CC1 Session 2026-03-27 02:00 ET
# Every item is a dispatchable build task via Telegram DM

---

## v003 — Intelligence (CURRENT — 85% complete)

### v003.1 — Remaining builds (dispatch via Telegram)

```
Task 1: "R1 validation 수정 — principles_summary full[:800] → full[:2000]. /intelligence/chat에서 R1 호출 시 context에 'Founder-requested via Telegram' 추가."
Status: DISPATCHED, worker running

Task 2: "v003 finalization — governance 5-layer 업데이트, worker self-test, 옛 인프라 정리, continuity 강화."
Status: DISPATCHED, worker running

Task 3: "Auto-learning — /intelligence/chat에서 응답 후 /api/learn 자동 호출."
Status: DISPATCHED, worker running

Task 4: "8200 재시작. 모든 코드 변경 반영. daemon_history.md에 ET STARTUP 로그 확인."
Status: PENDING — requires manual terminal command after all builds complete
Command: pkill -f genesis_os_v2 && cd ~/AI && uvicorn core.genesis_os_v2:app --host 127.0.0.1 --port 8200 & disown %1
```

### v003.2 — PASS criteria (all must be true)

- [ ] Telegram DM → DeepSeek V3.2 답 → 대표님을 앎
- [ ] "이거 빌드해" → [BUILD:] → R1 PASS → worker spawn → 완료 → TG 알림
- [ ] Daemon 30분 체크 동작 (daemon_history.md 증거)
- [ ] 아침 8am ET 보고 도착 (내일 확인)
- [ ] 저녁 11pm ET 보고 도착 (내일 확인)
- [ ] Auto-learning 동작 — 대화에서 directive/decision 추출
- [ ] conversations.db에 최근 50개 로드
- [ ] Governance 파일 5-layer 구조
- [ ] 옛 tmux 세션 제거
- [ ] R1이 Founder 요청 정상 통과, 위험 요청만 차단

---

## v004 — Genesis Operates (Founder takes a day off)

**Goal:** Genesis가 하루 동안 혼자 일할 수 있다.

### v004.1 — Standing Goals

```
Task 5: "Standing goals 시스템 빌드. ~/AI/intelligence/standing_goals.md 파일 생성. Daemon이 매 30분마다 standing goals를 체크하고, 진행 안 된 것이 있으면 자동 dispatch. 형식: goal_id, description, frequency (daily/weekly/on_change), last_executed, next_due."
Expected: standing_goals.md + daemon에 goal 체크 로직 추가

Task 6: "첫 standing goals 등록: 1) 매일 아침 awareness.md 업데이트 2) 매주 월요일 history.md에 주간 요약 추가 3) 매일 memory DB에서 중복 체크 + 정리 4) 매주 conversations.db에서 7일 이상 된 대화 요약 → conversation_summary.md"
Expected: standing_goals.md에 4개 goal 등록
```

### v004.2 — Proactive Intelligence

```
Task 7: "Proactive suggestion 시스템. Daemon이 매일 오전 9am ET에 awareness.md + standing goals + active tasks를 보고 DeepSeek R1에게 '오늘 Founder에게 제안할 것이 있는가?' 물어봄. 제안이 있으면 Telegram DM으로 전송."
Expected: daemon에 proactive suggestion 로직 추가

Task 8: "Task aging alert 강화. 72시간 이상 미완료 task → Telegram DM 알림. 7일 이상 → 자동 archive + Telegram 보고."
Expected: daemon에 aging 로직 추가
```

### v004.3 — Self-Healing

```
Task 9: "8200 health self-check. Daemon이 매 5분마다 http://localhost:8200/health 호출. 응답 없으면 자동 재시작 시도 (uvicorn 재실행). 3회 실패 시 Telegram DM으로 긴급 알림."
Expected: daemon에 self-health-check 로직 + 재시작 스크립트

Task 10: "Webhook 자동 복구. Daemon이 매 1시간마다 webhook 상태 확인. URL 비어있으면 자동 재등록. Telegram DM으로 '웹훅 복구' 알림."
Expected: daemon에 webhook 자동 복구 로직

Task 11: "launchd plist 생성. 8200이 Mac Mini 재부팅 시 자동 시작. ~/Library/LaunchAgents/com.genesis.intelligence.plist 생성. 로그는 ~/AI/logs/launchd_8200.log"
Expected: plist 파일 + launchctl load
```

### v004.4 — Memory Evolution

```
Task 12: "Memory decay 시스템. genesis_memory.py에 decay 로직 추가. 90일 이상 접근 안 된 memory → tier를 'archive'로 변경. 30일 이상 → confidence 0.1 감소. Daemon이 매주 일요일 decay 실행."
Expected: genesis_memory.py에 decay 함수 + daemon에 주간 decay 스케줄

Task 13: "Memory consolidation. 비슷한 내용의 memory 자동 병합. R1에게 '이 5개 memory를 하나로 요약해라' 요청 → 병합된 memory 저장, 원본 archive. Daemon이 매주 실행."
Expected: consolidation 함수 + daemon 스케줄
```

### v004.5 — CC1 Integration

```
Task 14: "session_handoff.md를 _build_system_prompt()에 추가. Desktop(CC1)에서의 결정이 Telegram(DeepSeek)에서도 반영됨. 모든 surface가 같은 맥락."
Expected: genesis_os_v2.py의 system prompt에 session_handoff.md 로드 추가

Task 15: "CC1 session summary 자동 저장. Desktop에서 CC1 세션이 끝나면 session_handoff.md 자동 업데이트. (현재는 CC1이 수동으로 씀 — 자동화 불가능하지만 CC1 prompt에 '세션 끝에 반드시 session_handoff.md 업데이트' 추가)"
Expected: CC1 bootstrap 파일에 session_handoff 자동 저장 지시 추가
```

### v004 PASS criteria

- [ ] Standing goals가 자동 실행됨 (daemon_history.md 증거)
- [ ] Proactive suggestion이 Telegram DM에 옴
- [ ] 72시간 미완료 task 알림 동작
- [ ] 8200 self-health-check 동작
- [ ] Webhook 자동 복구 동작
- [ ] launchd로 8200 자동 시작 (재부팅 테스트)
- [ ] Memory decay 동작
- [ ] Memory consolidation 동작
- [ ] CC1 session_handoff.md가 DeepSeek에 로드됨
- [ ] **ULTIMATE TEST: Founder가 24시간 Genesis에 아무 말 안 함. Genesis가 standing goals 실행 + 아침/저녁 보고 + proactive suggestion. 아무것도 안 깨짐.**

---

## v005 — First Revenue ($10K MRR)

**Goal:** Genesis가 클라이언트에게 서비스를 delivery하고 돈을 받는다.

### v005.1 — Capabilities Productize

```
Task 16: "Research capability productize. /api/research를 클라이언트 대면 서비스로 업그레이드. Input: prospect URL + industry. Output: 1-page prospect brief (pain points, design gaps, competitive analysis). 현재 research_module.py가 Ollama fallback — DeepSeek로 교체."
Expected: research_module.py가 DeepSeek V3.2 사용, 구조화된 brief 출력

Task 17: "Design capability productize. Figma MCP 연결 확인. design_module.py에서 '클라이언트 브리프 → Figma 디자인' 파이프라인 구축. Input: client brief + brand assets. Output: Figma file link."
Expected: design_module.py가 Figma MCP로 디자인 생성

Task 18: "Client request intake 시스템. Telegram group (클라이언트별) 또는 이메일로 요청 접수 → ~/AI/state/client_requests/ 에 저장 → 8200이 자동 dispatch."
Expected: client request intake endpoint + 파일 구조
```

### v005.2 — Revenue Pipeline Build

```
Task 19: "M2 Outreach 빌드. prospect list에서 개인화된 outreach 메시지 생성. Input: M1 research brief. Output: 이메일/LinkedIn 메시지 초안. Genesis가 초안 생성 → Founder 승인 → 전송."
Expected: outreach 메시지 생성 endpoint

Task 20: "M3 Sales 빌드. proposal 자동 생성. Input: research brief + pricing tier. Output: PDF proposal (문제 진단 → 해결 방안 → 가격). Genesis가 생성 → Founder 리뷰 → 전송."
Expected: proposal 생성 endpoint + PDF 출력

Task 21: "M7 Billing 빌드. Stripe subscription 설정. 3 tiers: Starter $997, Growth $2,997, Scale $4,997. 자동 invoicing. 결제 실패 → Telegram 알림."
Expected: Stripe 연동 + billing endpoint

Task 22: "M6 Client onboarding 빌드. 계약 체결 → 자동 onboarding sequence. Day 1: welcome + 접근 설정. Day 2: brand asset 수집. Day 3: 첫 요청 안내. Day 4: 첫 deliverable."
Expected: onboarding sequence 자동화

Task 23: "M5 Delivery 빌드. 디자인 완료 → 다중 포맷 export (PNG, SVG, PDF, Figma link) → 클라이언트 채널로 전송 → 피드백 수집 → revision routing."
Expected: delivery pipeline

Task 24: "M8 Portfolio 빌드. delivery 완료 → 자동 before/after case study 생성 → portfolio 페이지에 추가."
Expected: case study 자동 생성
```

### v005.3 — First Client (Dimsum GoGo)

```
Task 25: "Dimsum GoGo research brief 생성. M1 Research로 full prospect brief. 현재 상태, 경쟁사, 디자인 갭, 기회."
Expected: ~/AI/products/dimsum_gogo/research_brief.md
Prerequisite: Founder가 Jackson에게 연락 (Founder action)

Task 26: "Dimsum GoGo proposal 생성. M3 Sales로 proposal PDF. Research brief 기반."
Expected: ~/AI/products/dimsum_gogo/proposal.pdf

Task 27: "Dimsum GoGo 첫 deliverable. 계약 후 48시간 내. Menu redesign 또는 brand identity 시안."
Expected: Figma design + export files
```

### v005.4 — Scale to 3 Clients

```
Task 28: "Outreach campaign 시작. 10 prospects/day × 5 days. M1 research → M2 outreach → responses 추적."
Expected: 50 outreach messages sent, response tracking

Task 29: "Client 2 close. Response → meeting → proposal → contract."
Expected: signed contract + M6 onboarding started

Task 30: "Client 3 close. Same pipeline."
Expected: signed contract + M6 onboarding started

Task 31: "$10K MRR 확인. Stripe dashboard에서 3 clients active, monthly total ≥ $10K."
Expected: Stripe revenue confirmation
```

### v005 PASS criteria

- [ ] Research capability가 구조화된 brief 생성
- [ ] Design capability가 Figma에서 디자인 생성
- [ ] Outreach 메시지 자동 생성
- [ ] Proposal PDF 자동 생성
- [ ] Stripe billing 동작
- [ ] Client onboarding 자동화 동작
- [ ] Delivery pipeline 동작
- [ ] Dimsum GoGo = paying client
- [ ] 3 clients active
- [ ] **$10K MRR confirmed on Stripe**

---

## Beyond — The Movement

```
Task 32: "Genesis packaging. 다른 solo founder가 자기 Mac Mini에 Genesis를 설치할 수 있게 패키징. install.sh 스크립트. 필요한 것: Mac Mini, Claude Pro subscription, DeepSeek API key, Telegram bot."
Expected: install.sh + setup guide

Task 33: "Genesis documentation. 전체 아키텍처, 설정 방법, 사용 방법 문서화. ~/AI/docs/"
Expected: comprehensive documentation

Task 34: "첫 외부 founder 테스트. Genesis를 다른 사람에게 설치하고 피드백 수집."
Expected: pilot test + feedback report
```

---

## Summary — Build Order

```
Phase    | Tasks    | Timeline     | Blocker
---------|----------|--------------|--------
v003     | 1-4      | TODAY        | 8200 restart (manual)
v004.1   | 5-6      | Day 2       | v003 PASS
v004.2   | 7-8      | Day 2-3     | None
v004.3   | 9-11     | Day 3       | None
v004.4   | 12-13    | Day 4       | None
v004.5   | 14-15    | Day 2       | None
v004 TEST| —        | Day 5       | 24hr hands-off test
v005.1   | 16-18    | Day 6-8     | v004 PASS
v005.2   | 19-24    | Day 8-12    | v005.1
v005.3   | 25-27    | Day 12-15   | Jackson contact (Founder)
v005.4   | 28-31    | Day 15-25   | First client signed
Beyond   | 32-34    | Day 30+     | $10K MRR
```

---

## Cost Projection

| Phase | Monthly Cost |
|-------|-------------|
| v003 (now) | ~$29 (Claude $20 + DeepSeek $4 + electric $5) |
| v004 | ~$35 (more DeepSeek calls from daemon + proactive) |
| v005 | ~$45 (client-facing research + design generation) |
| Revenue at v005 | -$10,000 (income) |
| Net at v005 | **+$9,955/month** |

---

## Founder Actions Required (cannot be automated)

1. 8200 restart (terminal command) — TODAY
2. Jackson 연락 (Dimsum GoGo) — v005
3. Stripe account setup — v005
4. Client meetings — v005
5. Final proposal approval before sending — v005
6. 24hr hands-off test participation — v004

Everything else: Genesis builds it.
