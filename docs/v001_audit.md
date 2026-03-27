# Genesis AI v001 — Comprehensive Audit
**Date:** 2026-03-25
**Audited by:** Genesis AI Worker
**Scope:** Everything since Genesis AI (v001) and Genesis Chat were created

---

## 1. 기준이 명확하지 않은 것 (Unclear Standards)

### 1.1 아카이브 경로 충돌
**무엇:** CLAUDE.md에 아카이브 경로가 두 개 존재한다.
- Clean As You Go 섹션 (line 121): `~/AI/archive/`
- File Operations 섹션 (line 155): `/Volumes/LaCie/Genesis projects/archive/`

**왜 중요:** 새 세션마다 어디에 아카이브할지 추측해야 한다. 외장 드라이브가 연결 안 되어 있으면 아카이브 실패.
**제안:** 하나로 통일. `~/AI/archive/`는 존재하지 않는다(ls 확인). 외장 드라이브 경로 하나로 고정하거나, 로컬 fallback 규칙을 명시.

---

### 1.2 태스크 검증 기준 부재
**무엇:** tasks.json에 91개 태스크가 있다. 66개가 "done"이지만 `verified: false`. 24개가 "in_progress"이지만 결과 파일은 이미 존재. 검증을 누가, 언제, 어떻게 하는지 기준이 없다.

**왜 중요:** "Done Means Proven"이 원칙인데 66개 태스크가 증명 없이 done 상태. in_progress 태스크 24개가 실제로는 완료됐지만 상태 전이가 안 됨. 태스크 상태가 실제 상태를 반영하지 않으면 시스템 전체의 신뢰성이 무너진다.
**제안:**
1. Agent Loop에 자동 상태 전이 로직 추가: results/ 파일 존재 시 in_progress → done
2. 검증 기준을 태스크 생성 시 필수 필드로 강제 (현재 빈 문자열 허용)
3. 주 1회 stale task sweep 스케줄

---

### 1.3 디스패치 추적의 이중 경로
**무엇:** CLI Builder는 `tasks.json` + `state/results/`를 사용. Chat은 `chat_dispatch.json` + `chat_results/`를 사용. 두 경로가 독립적이고 교차 가시성이 없다.

**왜 중요:** Genesis는 "하나의 지능"인데 태스크 추적 시스템이 두 개. Chat에서 디스패치한 작업이 tasks.json에 안 나타날 수 있고, CLI에서 chat_results를 모른다. 전체 태스크 현황 파악 불가.
**제안:** 통합된 태스크 시스템. chat_dispatch.json → tasks.json으로 통합하거나, Agent Loop가 양쪽 모두 스캔하고 통합 뷰 제공.

---

### 1.4 `claims/` 디렉토리 규칙만 있고 구현 없음
**무엇:** CLAUDE.md Worker Instructions (line 645)에 "claim files before modifying: check `~/AI/state/claims/`"라고 되어있지만, 해당 디렉토리가 존재하지 않는다.

**왜 중요:** 다수 워커가 동시에 같은 파일을 수정하면 충돌 발생. 규칙이 있지만 인프라가 없으면 규칙이 지켜지지 않는다.
**제안:** claims/ 디렉토리 생성 + 간단한 claim/release 스크립트. 또는 이 규칙이 불필요하면 CLAUDE.md에서 제거.

---

### 1.5 INDEX.md 업데이트 기준 이탈
**무엇:** INDEX.md 마지막 업데이트가 2026-03-21. 그 이후 최소 10개 이상의 파일이 생성/수정됐는데 INDEX.md에 반영 안 됨. INDEX가 여전히 GenesisVault 경로를 6회 참조.

**왜 중요:** "파일이 인덱스에 없으면 공식적으로 존재하지 않는다"가 규칙인데, 인덱스 자체가 4일 동안 방치. GENESIS_MASTER.md, 새 연구 파일, 새 도구 등이 인덱스에 없다.
**제안:** INDEX.md를 현재 상태로 전면 업데이트. GenesisVault 참조 전부 제거 또는 DEPRECATED 표시. 세션 종료 체크리스트에 INDEX 업데이트 강제.

---

### 1.6 Bootstrap 파일 형식 불일치
**무엇:** CLAUDE.md는 `state/bootstrap/{session_id}.json` 형식을 명시하지만, 실제 파일은 `bootstrap/SESSION_CONTEXT.md` 하나만 존재 (state/bootstrap/에는 agent_ 접두사 파일 13개). session_id 형식(`s_YYYYMMDD_HHMM`)을 따르는 파일이 없다.

**왜 중요:** 세션 핸드오프가 실제로 명세대로 작동하지 않는다. agent_ 파일과 session_ 파일의 관계가 불명확.
**제안:** Bootstrap 파일 규칙을 실제 사용 패턴에 맞춰 업데이트하거나, 실제를 규칙에 맞춰 정리.

---

### 1.7 "Done Means Proven"의 적용 범위 모호
**무엇:** 원칙은 "스크립트 → 실행, 엔드포인트 → curl"이라고 하지만, 문서 작성, 디자인 문서, 연구 보고서의 "증명"이 뭔지 정의되지 않았다.

**왜 중요:** 전체 태스크의 절반 이상이 문서/연구/디자인. 이런 태스크에 "proven" 기준이 없으면 원칙이 코드에만 적용되고 나머지는 무시된다.
**제안:** 태스크 타입별 검증 기준 명시: 코드 → 실행, 문서 → 참조 정확성 + 형식 준수, 연구 → 소스 검증 + 구조 확인.

---

## 2. 필요하지만 없는 것 (Needed but Missing)

### 2.1 태스크 상태 자동 전이
**무엇:** 현재 Agent Loop가 30초 주기로 돌지만, results/ 파일이 있는 in_progress 태스크 24개의 상태를 업데이트하지 않는다.

**왜 중요:** 수동 상태 관리는 확장 불가. 91개 태스크에서 이미 파탄. 100개 넘으면 시스템 전체가 부정확해진다.
**제안:** Agent Loop에 state reconciliation 추가: results/{task_id}.json 존재 + status=done → tasks.json의 해당 태스크를 done으로 업데이트.

---

### 2.2 awareness.md 파일 자체가 없다
**무엇:** `~/AI/state/awareness.md`가 존재하지 않는다 (ls 확인). CLAUDE.md는 이것을 "THE BLOODSTREAM"이라 부르며 매 세션 시작 시 읽으라고 한다.

**왜 중요:** 시스템의 핵심 상태 파일이 없다. 새 세션이 시작될 때마다 시스템 상태를 파악할 수 없다.
**제안:** Agent Loop가 awareness.md를 주기적으로 생성/갱신하도록 구현. 또는 /api/context가 이 역할을 대체한다면 문서에서 awareness.md 의존성을 제거.

---

### 2.3 archive/ 디렉토리 없음
**무엇:** CLAUDE.md Clean As You Go에서 `~/AI/archive/`를 참조하지만 이 디렉토리가 존재하지 않는다.

**왜 중요:** 아카이브 지시를 받으면 실행 불가. 매번 디렉토리를 만들어야 하는데 이것도 불확실 (외장 vs 로컬 경로 충돌, 1.1 참고).
**제안:** mkdir -p ~/AI/archive/ 실행 + 경로 통일.

---

### 2.4 자동 태스크 정리(garbage collection)
**무엇:** results/ 디렉토리에 96개 파일. tasks.json에 91개 태스크. 대부분 완료됐지만 영원히 남아있다. 정리 메커니즘이 없다.

**왜 중요:** 파일이 계속 쌓이면 시스템이 느려지고, 현재 활성 작업을 찾기 어려워진다.
**제안:** 7일 이상 verified 또는 done 상태인 태스크를 아카이브하는 주기적 정리 스크립트.

---

### 2.5 Genesis Daily 전송 파이프라인 불안정
**무엇:** Genesis Daily (일일 브리핑)가 여러 차례 리디자인/수정됨 (t_20260325_028, 039, 040, 045, 049, 054, 059 — 최소 7개 태스크). 그러나 Telegram 전송이 작동하는지 불확실.

**왜 중요:** 파운더가 매일 아침 받아야 할 브리핑. 가장 가시적인 산출물인데 안정적으로 전달되지 않으면 Genesis의 신뢰도가 떨어진다.
**제안:** Genesis Daily를 단일 안정 버전으로 고정. 전송 실패 시 fallback (파일 저장 + 재전송 큐). 하루에 한 번 자동 검증.

---

### 2.6 Telegram 메시지 유실 방지
**무엇:** chat/CLAUDE.md에 MESSAGE PRIORITY RULE (BUG-1 Fix)이 있다. 도구 호출 중 도착한 메시지를 놓치는 문제. telegram_pending.json으로 완화하지만 근본 해결이 아님.

**왜 중요:** 파운더의 메시지를 놓치는 것은 관계의 핵심을 해친다. "항상 응답한다"가 첫 번째 규칙인데 구조적으로 메시지 유실 가능성이 있다.
**제안:** Agent Loop가 Telegram pending 메시지를 감지하면 Chat에 알림을 푸시하는 메커니즘. 또는 pending 메시지 5분 초과 시 자동 응답 트리거.

---

### 2.7 Cross-surface 대화 연속성의 실제 작동
**무엇:** CLI → conversation_store 쓰기가 end-of-session 6개 의무 중 하나인데, 실제로 매 세션 이것이 실행되는지 검증 방법이 없다.

**왜 중요:** Telegram Genesis가 CLI에서 무엇이 일어났는지 모르면 "하나의 지능" 원칙이 깨진다.
**제안:** Agent Loop가 conversations.db의 마지막 CLI 엔트리 timestamp를 확인, 24시간 이상 없으면 alert.

---

### 2.8 에러 핸들링 / 워커 실패 복구
**무엇:** 워커가 실패하면(crash, timeout, 잘못된 결과) 복구 메커니즘이 없다. 태스크가 in_progress에 영원히 머문다.

**왜 중요:** 24개 in_progress 태스크 중 일부는 실제로 실패했을 수 있다. 이를 감지하고 재시도하거나 실패로 마크하는 시스템이 없다.
**제안:** Agent Loop에 timeout 기반 실패 감지 추가 (생성 후 1시간 경과 + PID 없음 → failed로 전이).

---

## 3. 수정해야 할 것 (Needs Fixing)

### 3.1 tasks.json 상태 불일치 — CRITICAL
**무엇:** 24개 태스크가 "in_progress"이지만 모두 results/ 파일이 존재. 상태 전이가 일어나지 않았다.

**왜 중요:** 시스템의 핵심 상태 파일이 현실을 반영하지 않는다.
**수정:** 즉시 reconciliation 스크립트 실행: results/ 파일과 tasks.json 매칭 → 상태 업데이트.

---

### 3.2 66개 미검증 태스크 — HIGH
**무엇:** "done" 상태 태스크 66개 중 단 1개만 verified. "Done Means Proven" 원칙 위반.

**왜 중요:** 검증 없는 done은 신뢰할 수 없다. 실제로 완료됐는지 아무도 모른다.
**수정:** 일괄 검증 스크립트 — 각 태스크의 expected_output 경로 확인, 존재하면 verified로.

---

### 3.3 GenesisVault 미정리 — MEDIUM
**무엇:** GenesisVault가 DEPRECATED (2026-03-22)로 표시됐지만 여전히 5개 디렉토리가 존재. INDEX.md가 6회 참조.

**왜 중요:** "Clean As You Go" 원칙 위반. 새 세션이 deprecated 경로를 따라가면 잘못된 파일을 읽을 수 있다.
**수정:** GenesisVault의 필요한 파일을 ~/AI/로 마이그레이션 완료 확인 후 제거. INDEX.md에서 참조 업데이트.

---

### 3.4 state/conversational_identity.md DEPRECATED 잔재
**무엇:** CLAUDE.md Deprecated 섹션에 `~/AI/state/conversational_identity.md`가 deprecated로 표시됐고, 실제로 파일은 이미 없다. 하지만 INDEX.md에는 여전히 CANONICAL로 등재 (`~/AI/state/conversational_identity.md`).

**왜 중요:** INDEX에 없는 파일이 CANONICAL로 표시되어 있으면 혼란.
**수정:** INDEX.md에서 해당 항목 제거 또는 새 위치(~/AI/conversational_identity.md)로 업데이트.

---

### 3.5 end-of-session 6개 의무사항 실행 불확실 — HIGH
**무엇:** CLAUDE.md가 매 세션 종료 시 6개를 의무로 지정:
1. Genesis Stream 쓰기
2. session_report.md 쓰기
3. INDEX.md 업데이트
4. Bootstrap 업데이트
5. conversation_store 쓰기
6. Genesis Book 체크

이 중 실제로 매번 실행되는지 확인할 방법이 없다. INDEX.md가 4일 동안 업데이트 안 된 것으로 보아 최소 #3은 지켜지지 않고 있다.

**왜 중요:** 세션 간 연속성의 근간. 이것이 빠지면 다음 세션이 컨텍스트를 잃는다.
**수정:** end-of-session 체크리스트를 Agent Loop가 검증: 세션 종료 후 6개 항목 충족 여부 확인, 미충족 시 alert.

---

### 3.6 Genesis Daily 반복 리디자인 — MEDIUM
**무엇:** Genesis Daily가 최소 7개 태스크에 걸쳐 디자인/수정됨 (리팩토링 2회, 모듈화 2회, 버그 수정 1회, 추가 요구사항 2회). 모듈 구조가 여러 태스크에 걸쳐 비정형적으로 진화.

**왜 중요:** 반복적 수정은 초기 스펙이 불명확했다는 증거. 파운더 시간 소모.
**수정:** Genesis Daily의 최종 스펙을 하나의 문서로 고정. 이후 변경은 그 스펙을 기준으로.

---

### 3.7 uvicorn/Genesis OS 프로세스 없음 — VERIFY NEEDED
**무엇:** pgrep uvicorn이 결과를 반환하지 않았다. 그러나 /api/context가 응답했다.

**왜 중요:** Genesis OS가 어떤 방식으로 실행 중인지 확인 필요. 프로세스 이름이 다를 수 있지만 명확히 해야 한다.
**수정:** Genesis OS 실행 방식 확인 및 문서화. launchd plist의 실행 명령과 실제 프로세스 일치 확인.

---

## 4. CLAUDE.md 충돌 (Conflicting Directives)

### 4.1 아카이브 경로 모순 (CLAUDE.md 내부)
**위치:**
- CLAUDE.md line 121: `~/AI/archive/`
- CLAUDE.md line 155: `/Volumes/LaCie/Genesis projects/archive/`
- CLAUDE.md line 620-622: Key File Locations에서 `/Volumes/LaCie/Genesis projects/archive/`

**충돌:** 같은 파일 내에서 두 개의 아카이브 경로. `~/AI/archive/`는 존재하지도 않음.
**수정:** 하나로 통일. GENESIS_MASTER.md line 505도 `~/AI/archive/`를 사용하므로 MASTER와도 정렬 필요.

---

### 4.2 CLAUDE.md vs GENESIS_MASTER.md — 우선순위 사슬 모호
**위치:** CLAUDE.md line 1: "Canonical document: ~/AI/GENESIS_MASTER.md — all directives defer to it."

**충돌:** CLAUDE.md가 MASTER에 defer한다고 하지만, Claude Code가 실제로 읽는 것은 CLAUDE.md뿐. MASTER의 내용이 CLAUDE.md에 없으면 적용되지 않는다. 특히:
- MASTER의 Execution Directive v3 상세 내용 (intake format, dispatch format, reporting format)이 CLAUDE.md에는 "See GENESIS_MASTER.md"로만 되어 있음
- MASTER의 Honesty 섹션이 CLAUDE.md에는 없음 (Never Diagnose Without Data가 유사하지만 다름)
- MASTER의 "Internal Dispatch Format" 구조가 CLAUDE.md에 없음

**수정:** CLAUDE.md에 MASTER의 핵심 운영 규칙을 인라인하거나, 세션 시작 시 MASTER를 필수 읽기로 지정.

---

### 4.3 INDEX.md — DEPRECATED 파일을 CANONICAL로 표시
**위치:** INDEX.md "SESSION CONTROL" 섹션: `~/AI/state/conversational_identity.md` → CANONICAL

**충돌:** CLAUDE.md Deprecated 섹션에서 이 파일은 DEPRECATED로 표시. 실제로 파일이 존재하지 않음. 새 위치는 `~/AI/conversational_identity.md`.
**수정:** INDEX.md에서 경로를 `~/AI/conversational_identity.md`로 업데이트.

---

### 4.4 CLAUDE.md의 Priority Order vs 현실
**위치:** CLAUDE.md line 663-674: "CURRENT PRIORITY ORDER (locked 2026-03-22)"

**충돌:**
- 1-4번이 DONE이라고 GENESIS_MASTER.md에서는 표시 (✓)되어 있지만, CLAUDE.md에서는 여전히 미완으로 보임
- Memory audit "purge stale entries" — MEMORY.md에 feedback 15개가 피드백 기반 메모리. 실제 purge 여부 불확실
- "Ship VX"가 5번인데 VX는 4일+ 방치 상태 (MASTER의 "미완 / 블로킹" 섹션 확인)

**수정:** CLAUDE.md의 priority order를 현재 상태에 맞춰 업데이트. 완료된 것은 명시적으로 체크.

---

### 4.5 chat/CLAUDE.md vs CLAUDE.md — dispatch format 차이
**위치:**
- chat/CLAUDE.md: `chat_dispatch.json` (JSON array, append 방식)
- CLAUDE.md: `tasks.json` (단일 JSON 객체, tasks 배열)

**충돌 아닌 의도적 분리이지만:** 두 시스템 간 통합이 없다. chat에서 디스패치한 태스크가 tasks.json에 기록되지 않는다. 전체 작업 현황을 한 곳에서 볼 수 없다.
**수정:** Agent Loop가 chat_dispatch 완료 태스크를 tasks.json에도 기록하는 sync 로직 추가.

---

### 4.6 INDEX.md의 GenesisVault 참조
**위치:** INDEX.md 전체에 6개 GenesisVault 참조:
- `GenesisVault/Architecture/governance/genesis_governance_model.md` — CANONICAL
- `GenesisVault/Architecture/frameworks/genesis_quality_layers.md` — CANONICAL
- `GenesisVault/Architecture/frameworks/self_correction_layer.md` — CANONICAL
- `GenesisVault/Architecture/skills/genesis-build/SKILL.md` — CANONICAL

**충돌:** GenesisVault는 2026-03-22에 DEPRECATED. 하지만 INDEX는 이 파일들을 CANONICAL로 표시. 파일이 ~/AI/로 마이그레이션됐는지 확인 필요.
**수정:** 각 파일의 ~/AI/ 내 위치 확인 → INDEX 업데이트. 마이그레이션 안 된 파일은 마이그레이션 후 업데이트.

---

### 4.7 CLAUDE.md에 Soul Synced 날짜 불일치
**위치:**
- CLAUDE.md line 5: `Soul Synced: 2026-03-22`
- conversational_identity.md line 4: `Soul Synced: 2026-03-23`

**충돌:** Soul sync 날짜가 다르다. 둘 중 하나가 뒤에 업데이트됐는데 다른 쪽이 sync되지 않았다.
**수정:** 두 파일의 Soul 섹션 비교 → 불일치 있으면 최신으로 동기화. Synced 날짜 통일.

---

### 4.8 CLAUDE.md "Two Modes" 중복 정의
**위치:**
- CLAUDE.md "DISPATCH PROTOCOL" 섹션 (line 185-224): Think Mode vs Build Mode 상세 정의
- CLAUDE.md "TWO MODES" 섹션 (line 340-356): Think Mode vs Build Mode 다른 표현으로 재정의

**충돌:** 같은 개념이 두 번 정의됨. 미묘한 차이 존재:
- DISPATCH PROTOCOL: "Build Mode = dispatch to CLI worker. Every time."
- TWO MODES: "Build Mode = Genesis breaks it down, dispatches, tracks, delivers."
첫 번째는 strict rule, 두 번째는 workflow description. 새 세션이 어느 것을 따라야 하는지 모호.
**수정:** 하나로 통합. TWO MODES 섹션을 DISPATCH PROTOCOL로 리다이렉트하거나 병합.

---

## 요약: 최우선 수정 항목

| 순위 | 항목 | 영향 | 난이도 |
|------|------|------|--------|
| 1 | tasks.json 상태 불일치 수정 (3.1) | 시스템 신뢰 | 스크립트 1개 |
| 2 | awareness.md 생성/자동 갱신 (2.2) | 세션 연속성 | Agent Loop 수정 |
| 3 | 아카이브 경로 통일 (4.1) | 모든 아카이브 작업 | CLAUDE.md 수정 |
| 4 | INDEX.md 전면 업데이트 (1.5, 4.3, 4.6) | 거버넌스 | 수동 작업 |
| 5 | 태스크 자동 상태 전이 (2.1) | 운영 효율 | Agent Loop 수정 |
| 6 | end-of-session 검증 (3.5) | 세션 연속성 | Agent Loop 수정 |
| 7 | chat dispatch ↔ tasks.json 통합 (1.3) | 전체 가시성 | 아키텍처 결정 |
| 8 | CLAUDE.md 중복 섹션 정리 (4.8) | 명확성 | 편집 |

---

*이 감사는 파일 시스템 실제 상태, CLAUDE.md, GENESIS_MASTER.md, chat/CLAUDE.md, INDEX.md, tasks.json, state/ 디렉토리를 기반으로 작성됐다. 추측이 아닌 검증된 사실만 포함.*
