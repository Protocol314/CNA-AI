# S03 · 시스템 아키텍처

| 유형 | 관련 단계 | 연구 질문 |
|---|---|---|
| 설계 명세 | P1~P6 | [RQ1](research/RQ1.md) · [RQ5](research/RQ5.md) |

## 연구 질문

어느 구성요소가 상태를 갱신하고 누가 이를 검증하는가?

## 자료와 방법

쓰기 권한과 관측 경계를 나눈 뒤 명령과 사건의 흐름을 추적한다.

### 컴포넌트

```mermaid
flowchart LR
  C[Codex Root / Experiment Planner] --> Q[Durable Job Queue]
  Q --> R[Match Runner]
  R --> S[Seat Gateway]
  S --> A[2-10 Astra logical seats]
  A --> S
  S --> R
  R --> E[Authoritative Rule Engine]
  E --> D[(Append-only event log + snapshots)]
  E --> P[Versioned rules / scenario / RNG]
  D --> V[Independent Replay Verifier]
  V --> B[Validated results / leaderboard]
  D --> U[Read-only Observer]
  Q --> X[Isolated Search Workers]
  X --> E
```

그림은 목표 시스템의 책임 관계를 나타낸다. 검색 worker는 공식 경기의 엔진을 공유해서 수정하지 않고 독립 snapshot fork로 탐색한다. 모든 명령은 Match Runner에서 serialize되고 E만 공식 상태를 수정한다.

| 컴포넌트 | 입력 | 출력/책임 |
|---|---|---|
| rulecore | state, command, RNG stream, ruleset | new state, event batch 또는 rejection |
| scheduler | phase graph, state | next decision window, auto events |
| rulesdata | 권리 확인 데이터, manifest | immutable indexed assets |
| seat gateway | seat identity + version | redacted observation, legal commands, structured action |
| policy adapter | observation + budget | candidate/action, usage, structured summary |
| match runner | run manifest | validated event stream, terminal report |
| search worker | snapshot, scope, budget | candidate branches, search evidence (공식 상태 미수정) |
| replay verifier | frozen artifacts, events | verification report, mismatch position |
| registry/queue | jobs, leases, budgets | status, idempotency, allocation |
| observer | event materialization | read-only visualization |

### 구성요소별 초기 제안

아래 구조는 설계 초기의 예시다. 현재 경로와 새 작업의 배치 기준은 [저장소 안내](../README.md)와 [작성 지침](STYLE.md)을 따른다.

```text
CNA-AI/
  AGENTS.md                  # 이 패키지 제공
  docs/                      # 이 패키지 제공
  src/cna_core/              # 향후: state, rules, phases, rng, victory
  src/cna_data/              # 향후: loaders, schema validation
  src/cna_agent/             # 향후: observation, adapter, policy, gateway
  src/cna_runner/            # 향후: match, queue, checkpoint, batch
  src/cna_search/            # 향후: enumerator, solver, rollouts
  src/cna_verify/            # 향후: independent replay
  schemas/                   # 향후: manifests, event, command, observations
  rules/                     # 향후: cases, adjudications, provenance
  data/public/               # 향후: 권리 확인한 독자 자료만
  data/private/              # 향후: 로컬 비공개 권리 제한 자료
  tests/                     # 향후: unit/fixture/integration/replay/security
  runs/                      # 향후: per run immutable artifacts (gitignore)
  experiments/               # 향후: frozen manifests / published aggregates
  ui/                        # 향후: static observer
  harness/                   # 운영 가이드/개발 증거
  templates/                 # 양식
```

### 데이터 흐름과 격리

Runner가 엔진의 다음 decision window를 확인하고 해당 좌석에 관측 snapshot을 제공한다. 응답에는 `run_id`, `seat_id`, `state_version`, `decision_id`, `command_id`가 있어야 한다. Engine은 스키마·권한·유효 시점·자원·규칙 검사를 한 뒤 원자적으로 이벤트를 커밋한다. 멀티 에이전트 응답 순서는 프로토콜이 지정한 결정 순서로 정규화한다. 정식 RNG는 서버 내부에서만 소비한다.

한 경기의 직렬성은 보존하고 여러 경기와 독립 분기만 병렬화한다. JSONL/SQLite 연결을 여러 에이전트에 쓰기 가능하게 노출하지 않는다. 다수 writer가 필요한 시스템은 경기별 파일을 쓴 뒤 인덱스만 중앙 집계한다. `run_id`마다 lease 및 fencing token을 두어 stale worker가 commit하지 못하도록 한다.

### 실행 인터페이스 (구현 예정 명세)

CLI 명령명은 제안이며 Codex CLI 자체의 명령이 아니다.

| 명령 | 목적 |
|---|---|
| `cna rules audit --profile FULL-STRICT` | 규칙 커버리지 및 미해결 검사 |
| `cna topology enumerate --min 2 --max 10` | 모든 분할 ID와 배치 확인 |
| `cna run --manifest <path>` | 승인된 단일 경기 실행 |
| `cna resume --run <id>` | 동일 manifest 재개 |
| `cna batch --manifest <path>` | 예산 제한 실행 |
| `cna search --manifest <path>` | 분기/정책 탐색 |
| `cna replay --run <id> --verify` | 독립 재생 및 비교 |
| `cna report --experiment <id>` | 정량 집계 |

exit code 계약: 0 성공(명령의 의미에 따른 성공이며 승리와 다름), 2 잘못된 입력, 3 규칙 미해결, 4 budget/timeout, 5 integrity failure, 6 unavailable model/adapter. 스키마는 semantic versioning과 별도 migration 도구를 갖춘다. 실행 중 schema mismatch는 즉시 중단한다.

### 엔진 최적화 원칙

게임 연산을 UI와 모델 호출로부터 분리하고 auto phase는 렌더링 없이 진행한다. 해시된 불변 지형·표 공유, 인접성 인덱스, 정수/유리수 단위, copy-on-write snapshot, 결정적 캐시를 우선한다. 캐시 키는 규칙·state version·관측 권한·입력을 모두 포함한다. 캐시가 RNG 소비 순서나 법적 행동을 바꾸지 못하도록 검증한다.

## 결과

이 문서는 검토 기준을 정의한다. 관측 결과와 미실행 항목은 [RQ1](research/RQ1.md) · [RQ5](research/RQ5.md)에 구분해 기록한다.

## 한계

구성도만으로 실행 격리나 처리량을 입증할 수 없다.

## 재현과 근거

[연구 색인](README.md) · [검증 자료](../harness/README.md) · [문서 작성 지침](STYLE.md)
