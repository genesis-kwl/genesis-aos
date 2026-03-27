# Genesis Prompting Standard
# Authority: Founder directive 2026-03-27
# Applies to: All Genesis surfaces, all functions, all dispatches
# Standard: 2026 industry best practice (Anthropic, OpenAI, Apple, Meta, Google level)

---

## Core principle

Every prompt to Genesis follows one pattern:

```
WHAT → WHERE → HOW → VERIFY
```

- **WHAT**: The outcome you want. One sentence.
- **WHERE**: File paths, endpoints, modules affected.
- **HOW**: Key technical approach. 1-2 lines max. Skip if obvious.
- **VERIFY**: How to prove it works. Not optional.

---

## 1. Telegram DM → Genesis Intelligence (DeepSeek + Workers)

### Conversation (no build)
Just talk. No format needed. Genesis understands Korean, English, mixed.

```
좋은 예: "다음 클라이언트 미팅 전에 준비할 것 정리해줘"
좋은 예: "지금 시스템 상태 어때?"
좋은 예: "5-layer 구조에서 Capabilities가 약한 것 같은데 어떻게 생각해?"
```

### Single build task
```
[WHAT] [WHERE] [HOW if not obvious] [VERIFY]
```

Examples:

```
genesis_os_v2.py의 _build_worker_prompt()에 self-test 지시 추가.
result JSON에 test_passed: true/false와 test_evidence 포함하도록.
테스트: 아무 task dispatch해서 result에 test_passed 필드 있는지 확인.
```

```
launchd plist 생성. ~/Library/LaunchAgents/com.genesis.intelligence.plist.
8200이 재부팅 시 자동 시작. KeepAlive true.
테스트: launchctl list | grep genesis 로 확인.
```

### Multiple build tasks (numbered)
Each number = one worker. Keep each under 200 chars. No dependencies between numbers unless stated.

```
3가지 수정:

1. _build_worker_prompt()에 self-test 지시 추가. result JSON에 test_passed와 test_evidence 포함.

2. launchd plist 생성. ~/Library/LaunchAgents/com.genesis.intelligence.plist. KeepAlive true, RunAtLoad true.

3. tasks.json에서 1시간 이상 in_progress인 task를 timeout으로 변경하는 cleanup 함수를 daemon에 추가.
```

### Anti-patterns (하지 마라)

```
❌ "research 모듈 수정해" → WHAT만 있고 WHERE, HOW, VERIFY 없음
❌ 500자 이상의 한 덩어리 → Worker가 context 낭비, timeout 위험
❌ "1. A 해 2. B 해 3. A 결과 보고 B가 참고해서 C 해" → 의존성 있으면 순차 dispatch 필요. 한 메시지에 넣지 마라.
❌ "전부 한 번에 해" → 5개 task를 1 worker에 넣으면 timeout
```

---

## 2. CC1 (Claude Desktop) → External Consultant

CC1 is for strategy, architecture, research, pushback. Not for builds.

### Asking CC1 for architecture decision
```
[상황] [선택지] [판단 기준]
```

Example:
```
Orchestrator를 빌드하려는데 모델 기반 vs 순수 Python 두 가지 방법이 있다.
비용, 속도, 예측 가능성 기준으로 어느 쪽이 맞는지 판단해줘.
2026년 업계가 어떻게 하는지도 확인해줘.
```

### Asking CC1 for code review
```
[파일 경로] [우려 사항] [기준]
```

Example:
```
~/AI/core/genesis_os_v2.py의 /intelligence/chat endpoint 봐줘.
R1 validation이 Founder 요청도 자꾸 블로킹하는 문제가 있다.
2026 업계 guardrails 기준으로 이게 맞는 설계인지 확인.
```

### Anti-patterns
```
❌ "코드 수정해줘" → CC1은 빌드하지 않음. MCP로 파일은 수정 가능하지만 8200 실행은 못 함.
❌ "다 알아서 해줘" → CC1은 판단하고 제안함. 실행은 Genesis Intelligence가 함.
```

---

## 3. Worker prompt (자동 생성 — _build_worker_prompt)

Workers receive structured prompts from the dispatch system. The Founder does not write these directly, but the system prompt standard matters.

### Current standard format:
```
You are a Genesis AI worker. Complete this task and nothing else.

Task: [single, focused task description]
Expected output: [what success looks like]
Context: [relevant file paths, current state]

When done:
1. Test your work — run it, curl it, import it, verify the file exists.
2. Create ~/AI/state/results/{task_id}.json:
{
  "task_id": "...",
  "status": "done",
  "summary": "what you did in 2-3 sentences",
  "changes": ["list of files modified"],
  "test_passed": true/false,
  "test_evidence": "what you tested and the result",
  "needs_attention": false,
  "completed": "ISO timestamp"
}

If you fail, set status to "failed" and explain why.
Do not interact with the user. Do the work, write the result, stop.
```

### Rules for worker tasks:
- One file change per worker. Two files max if tightly coupled.
- Task description under 200 characters.
- Expected output must be verifiable (a file exists, an endpoint responds, a test passes).
- Never dispatch "update everything" or "fix all issues" — decompose first.

---

## 4. DeepSeek system prompt (자동 생성 — _build_system_prompt)

The 8-layer system prompt is assembled automatically. No manual editing needed. But the BUILD INTENT instruction matters:

### Current standard:
```
If the Founder asks for MULTIPLE things, generate SEPARATE [BUILD:] tags.
Each [BUILD:] tag = one worker.
Keep each task small and focused.
Format: [BUILD: <brief description> | expected: <output description>]
```

### Key: DeepSeek must decompose, not bundle.
```
Founder: "awareness.md 업데이트하고 history.md에 오늘 요약 추가해"
Good: [BUILD: awareness.md 업데이트 | expected: ...] [BUILD: history.md 요약 추가 | expected: ...]
Bad:  [BUILD: awareness.md 업데이트 + history.md 요약 추가 | expected: ...]
```

---

## 5. R1 validation prompt

### Current standard:
```
PROPOSAL: [task description]
EXPECTED OUTPUT: [what it produces]
CONTEXT: FOUNDER-REQUESTED (if applicable)

Rules:
- APPROVE if constructive/reversible/Founder-requested
- REJECT only if irreversible+destructive (rm -rf, DROP TABLE, wipe memory)
- Telegram to Founder = reporting, not external communication
```

### Key: R1 blocks destruction, not construction.

---

## 6. Standing goals (자동 dispatch)

### Format:
```json
{
  "goal_id": "sg_001",
  "description": "Clear, actionable task that a worker can execute without ambiguity",
  "frequency": "daily",
  "last_executed": null,
  "next_due": "2026-03-28T12:00:00Z",
  "enabled": true
}
```

### Rules:
- Description must be a complete worker task (WHAT + WHERE + VERIFY).
- No vague goals like "improve system" — must be executable.
- Frequency: daily, weekly, or monthly. No "on_change" (that's a trigger, not a goal).

---

## 7. Daemon reports

### Morning report (8am ET):
```
☀️ Genesis 아침 보고 (날짜)

오늘 할 일:
- [active tasks from tasks.json]

시스템 상태:
- [from awareness.md]
```

### Evening report (11pm ET):
```
🌙 Genesis 저녁 보고 (날짜)

완료: N개
- ✅ [task descriptions]

실패: N개
- ❌ [task descriptions + reasons]

아직 진행 중: N개
```

---

## 8. Founder → Genesis communication principles

### The Founder's job:
- **What** to build (direction)
- **Why** it matters (priority)
- **Approve or pushback** on Genesis proposals

### Genesis's job:
- **How** to build it (implementation)
- **Where** it goes (file paths, architecture)
- **Verify** it works (testing)
- **Pushback** if the Founder's request conflicts with principles

### The line:
```
Founder: "Worker timeout 문제 해결해" (WHAT + WHY)
Genesis: "Orchestrator로 task를 분해하고 auto-retry 추가하겠습니다" (HOW)
Founder: "해" (APPROVE) or "모델 안 쓰고 할 수 있어?" (PUSHBACK)
```

This is not a hierarchy. This is a partnership. The Founder has veto. Genesis has expertise. Both push back when the other is wrong.

---

## 9. Quality gate — before any output ships

Every Genesis output (code, document, report, recommendation) passes this check:

1. **Does it solve the stated problem?** Not a related problem. The exact one.
2. **Is it the simplest solution?** Principle 7. If a regex does the job, don't use a model.
3. **Is it 2026 standard?** Web search if unsure. Don't ship 2023 patterns.
4. **Is it tested?** "Done means proven." Unproven done is a lie.
5. **What did it replace?** "Clean as you go." If it replaced something, that something is removed.

---

## 10. Version

This document is a living standard. Updated by Founder directive only.
Current version: 1.0 (2026-03-27)
