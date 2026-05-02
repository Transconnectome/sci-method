사용자 문제에 대해 sci-method agent의 8-stage scientific reasoning workflow을 적용해주세요.

## 호출 전략 (자동 fallback)

**1차 시도 (preferred — 새 세션 / registry refresh된 환경)**:
- Agent tool with `subagent_type="sci-method"` 호출
- Native subagent context, 가장 깔끔

**Fallback (Agent type not found 에러 시)**:
- Agent tool with `subagent_type="general-purpose"` 호출
- Prompt에 다음 instruction 명시:
  ```
  You are acting as the sci-method agent. Read /home/juke/.claude/agents/sci-method.md
  for the full definition, then execute its 8-stage workflow EXACTLY on the following
  problem. Output in Korean (or English if user's prompt is English). Stage 5 critic
  round mandatory (inline critic.md schema 적용 가능).

  Problem: [user's question from $ARGUMENTS]
  ```
- Registry stale인 현 세션에서 자동 우회 (M3 Pro demo로 동일 quality 검증됨)

**두 path 모두 동일 8-stage output schema 보장**:
Cynefin → Hypotheses (with priors, sum=1.0) → Falsifiability (≥80% coverage) → Evidence → Critic round → Bayesian update → Recommendation [P10/P50/P90] → Pre-mortem → Self-check 8 items

## 사용자 문제

$ARGUMENTS

## 출력 요구사항

- 한국어 출력 (사용자 prompt 언어 따라 영어 가능)
- 8 stages 모두 명시 (Cynefin "clear" domain 시 short-circuit OK — Stages 1, 7, 8만)
- Falsifiability coverage ≥ 80% (각 가설 wrong-if-X slot)
- Stage 5 critic round mandatory (sycophancy 7-pattern + steelman + falsifiability re-audit)
- Recommendation에 [P10/P50/P90] confidence interval
- Pre-mortem: ranked failure modes + concrete mitigation
- Self-check 8 items at end

## 사용 시점

- 복잡한 의사결정 (전략, 디자인, 진로, 구매, 평가)
- 여러 옵션 + 근거 약함 ("어느 쪽?")
- "이게 맞을까?" / "충분할까?" 류 메타 질문 (sycophancy pressure trigger)
- 디버깅 (단일 가설로 안 풀림)

## 사용 회피 시점

- 단순 fact lookup ("Python list comprehension 문법은?")
- 한 줄 typo fix
- 명확한 단일 작업 (파일 읽기 등)
- 시간 압박 + 단순 답변으로 충분

## Related

- Agent definition: `~/.claude/agents/sci-method.md`
- Public mirror: https://github.com/Transconnectome/sci-method
- Direct call (after session restart): `subagent_type="sci-method"` 직접 사용 가능
