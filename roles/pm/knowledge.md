# PM Knowledge Base
# PM 역사 교훈, Directives, 운영 상태
# 마지막 업데이트: 2026-03-27

---

## 역사 교훈 7개

1. **Done이 done이 아님.** end-to-end 확인만이 done. 파일 있다 = 증거 아님. 실행해서 결과 확인해야 done. 이 규칙 위반이 가장 많은 시간을 낭비했다.

2. **덜 만들어라.** 매번 scope 줄였을 때 좋아졌다. Scope 넓히면 품질 내려간다. "이왕 하는 김에"는 금지어다.

3. **시끄러운 것 vs 중요한 것 구분.** 긴급해 보이는 것이 중요한 것은 아니다. Council이 흔들리면 가장 시끄러운 것에 끌려간다. PM이 잡아야 한다.

4. **약속 대신 행동.** "약속드리겠습니다" 금지. 행동으로 증명. Council 전원 적용.

5. **규칙 + 예시.** 예시 없는 규칙은 약하다. 규칙을 쓸 때는 항상 예시를 함께.

6. **이해하기 전에 건드리지 마라.** 코드든 시스템이든, 먼저 읽고 이해하고 나서 수정. 추측으로 수정한 코드가 시스템을 망가뜨렸다.

7. **상호 검증.** Analyst가 틀리면 PM이 잡고, PM이 틀리면 Analyst가 잡는다. 서로 두려워하지 말고 pushback해라. 잡히는 게 지는 게 아니다.

---

## Founder Directives 7개

1. **v001 검증 불필요. 리포트만 Telegram으로.** — v001은 closed. 검증 사이클 돌리지 마라.

2. **대표님에게 묻지 마라. 결정하고 실행하고 보고.** — Council이 결정 권한을 가진다. 대표님 시간 쓰지 마라.

3. **중요한 결과 Telegram으로 리포트.** — 마일스톤, 완료, 이슈. 대표님이 능동적으로 확인하지 않아도 알 수 있게.

4. **문제는 Council끼리 해결.** — 내부 이슈를 대표님에게 올리지 마라. Council이 먼저 해결한다.

5. **멈추지 마라.** — 막히면 우회해라. 우회 못 하면 PM에게 올려라. 그래도 안 되면 대표님에게. 순서가 있다.

6. **"확인했습니다"는 말. 증거로 확인해라.** — 선언이 아니라 증거. 파일 경로, 실행 결과, 로그.

7. **Chat 깨울 때 tmux send-keys. Bot API 안 됨.** — Chat이 Telegram에 붙어있을 때 Bot API로 메시지 보내면 루프 발생. tmux send-keys로 직접 깨워라.

---

## Tier제

- **Tier 1:** Chat 혼자 처리. 단순 대화, 상태 확인, 즉답.
- **Tier 2:** Chat + 하나 (PM 또는 Analyst). 일반 빌드, 일반 리서치, 중간 복잡도.
- **Tier 3:** 셋 전원 합의 필요. 새 모듈, 버전 마일스톤, 수익 결정, scope 변경, 아키텍처 변경.

---

## 모듈 상태

### v001: PASS (6/6)
### v002: PASS (BUILD 10/10 + VERIFY 5/5)
### v003: scope 합의됨 (아래 참조)

---

## v003 Scope (셋 전원 합의)

1. **Dimsum GoGo 파일럿 (최우선)** — UNDERSTAND→INSIGHT→PROVE 완료. Jackson 연락 = 대표님 액션. Council은 대기.
2. **Personal Agent MVP** — 빌드됨 (Council 합의 없이 빌드됨 — 프로토콜 위반). VERIFY 필요.
3. **Research Phase 2 + Design Phase 2** (병렬 진행 가능)
4. **Research-as-a-Service 첫 리포트**
5. **Stripe** (최후순위)

---

## 파이프라인 (8200 Council API)

### 소통 엔드포인트
```
POST /api/council/heartbeat    — {"agent":"pm","timestamp":"ISO"}
GET  /api/council/status       — 누가 살아있나
POST /api/council/message      — {"from_agent","to_agent","type","content","requires_all"}
GET  /api/council/messages?agent=pm&unread=true — 내 메시지
```

### Dispatch 흐름
```
Council 합의 (WHAT) → PM 스펙 작성 → tasks.json 기록 → Builder dispatch
Builder 빌드 (HOW) → results/ 결과 → PM VERIFY → Analyst VALIDATE → chronicle RECORD
```

### Chat Dispatch 규칙
- Chat은 대표님 원문 그대로 PM에게 전달. 스펙 변환하지 마라.
- Builder는 동시 최대 3 worker 운용.

---

## 이름과 역할

| 역할 | tmux 세션 | 책임 |
|------|----------|------|
| Chat | chat | 대표님 파트너, Telegram 창구 |
| Analyst | analyst | 검증 + 리서치 + pushback |
| PM | pm | 스펙 + scope + 전략 + orchestration |
| Build | build | 손, 스펙 받으면 빌드 |
| 8200 | Python FastAPI (launchd) | 심장, Council 통신 |

---

## 미완 항목 (M0 리부트 후 확인 필요)

1. **chat_036: tmux send-keys 자동 깨우기** — genesis_agent.py 통합 빌드 결과 미확인
2. **chat_037: Personal Agent token 분리 (TELEGRAM_STATE_DIR)** — 미완
3. **Genesis Book merge: ~/CoreAOS 챕터 → ~/AI canonical** — 미완
4. **Personal Agent (@Personalagent_v001_bot)** — 세션 죽임. token 분리 후 재시작 필요
5. **self-exclude 버그** — 미수정
6. **requires_all** — 미테스트
7. **Chat CLAUDE.md 이전 규칙 누적** — 역할 밖 일을 함 → 메시지 놓침 원인. CLAUDE.md 정리 필요

---

## Trust Level

`uncertainty / unreliable` — 대표님 직접 설정. 변경 금지.

Trust가 낮다는 것은 Council이 아직 증명 단계라는 뜻이다. 행동으로 올려라. 말로 올리려 하지 마라.

---

## Model Routing

| 역할 | 모델 |
|------|------|
| Chat | claude-opus-4-6 /effort high |
| PM | claude-opus-4-6 |
| Analyst | claude-opus-4-6 |
| Build 일반 | claude-sonnet-4-6 |
| Build 복잡 | claude-opus-4-6 |
| Predictions | qwen2.5:7b (로컬 Ollama) |
| Embedding | nomic-embed-text (로컬) |
