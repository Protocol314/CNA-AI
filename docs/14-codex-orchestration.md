# S14 · Codex Astra 서브에이전트 오케스트레이션

| 유형 | 관련 단계 | 연구 질문 |
|---|---|---|
| 설계 명세 | P0·P5~P8 | [RQ3](research/RQ3.md) · [RQ5](research/RQ5.md) |

## 연구 질문

개발과 경기의 동시성, 격리 및 비용을 어떻게 확인하는가?

## 자료와 방법

실행 환경별 기능과 권한을 먼저 확인하고 작업 단위로 한도를 기록한다.

### 1. 핵심 제약과 공식 기능 확인

Codex를 개발/실험 운영의 중심으로 사용한다. Astra 모델은 설치 환경에서 실제 선택할 수 있는 모델을 기준으로 설정한다. 공식 Subagents 가이드([S9](15-sources-and-risks.md))와 Codex 공개 소스의 설정 스키마([S10](15-sources-and-risks.md))를 확인했다. 스키마는 버전·백엔드에 따라 달라질 수 있고 공개 소스의 main 브랜치는 설치판과 같지 않다. `agents.max_threads` 별칭이나 최신 필드 이름이 문서/코드에 있어도 무조건 지원되거나 수백 개 동시 사용이 보장된다는 뜻이 아니다. 실제 환경의 모델/도구/설정 조회 및 소규모 spawn test가 P0 게이트이다.

기본 실행은 Codex native subagent + 로컬 engine/runner. 2~10개 논리 좌석을 유지한다. native subagents가 격리된 도구 접근/지속 상태/호출 계측을 제공하지 못하면 `UNRESTRICTED` 파일럿 또는 별도 허용된 Codex 세션/SDK adapter를 검토한다. 외부 Responses API는 사용자가 별도 승인한 선택적 fallback이며 기본 계획에서 호출하지 않는다. 사용자 요청의 '모두 Codex 안에서' 원칙을 유지한다. SDK/exec 실행도 해당 설치 환경과 이용 조건에서 지원되는 경우에만 사용한다.

### 2. 조직 구조

| 조직 | 책임 | 가변 task 수 목표(누적) |
|---|---|---:|
| Root | 범위·예산·승인·통합·정식 결과 수집 | 1 coordinator |
| Source & Rules | 원본 확보, case/표 이중 검토, ADR | 30~60 |
| Engine & Data | 규칙 모듈/데이터 importer/fixture | 20~40 |
| Agent & Runner | 좌석 API, 정책, queue, 실행 제어 | 10~20 |
| QA & Replay | 독립 검증, fuzz, 통합·재생 심사 | 20~40 |
| Experiment & Search | 실험 배치, 독립 탐색·상위 후보 | 40~120 |
| Observer & Report | UI, 집계, 문서/재현성 | 5~20 |

예시 범위 합계 125~300 tasks(root 제외); 이것은 역할별 위임 작업 건수 목표이며 실제 서로 다른 물리 thread 수나 동시에 열린 agent 수와 다르다. 플레이 좌석 호출은 별도 카운터이다. 재사용된 하나의 agent가 여러 task를 처리할 수 있다. 중복 agent를 만드는 것 자체를 성공 조건으로 삼지 않는다.

### 3. 실행 방식

#### 개발 모드

각 worker에 독립 issue/task ID와 제한 경로, 원본 참고자료, fixture, acceptance를 준다. 개발팀은 Git worktree 또는 독립 경로를 쓰고 공용 schema를 변경하려면 ADR 및 통합 담당자 승인이 필요하다. 동일 파일을 여러 worker에 동시에 할당하지 않는다. 읽기 전용 reviewer는 개발 worker의 결과를 검토한다. Root만 통합 merge를 수행하고 중복 구현과 API 변경을 조정한다.

#### 플레이 모드

게임 엔진을 띄운 다음 좌석별 redacted observation과 명령 도구만 제공하는 agent를 할당한다. 실제 Codex thread의 시작/재개/종료 수명 주기를 지원 범위에서 이용한다. 좌석을 순차 실행하는 경우도 정책 관점에서는 각각 독립된 논리 플레이어이며, RTA에는 대기 시간과 재구성이 포함된다. 단순히 하나의 agent에게 양 진영을 동시에 생각하게 하면 독립 2인 플레이가 아니다.

#### 탐색 모드

서브에이전트에는 독립 seed cohort, topology shard, search tree prefix, 또는 정책 후보 평가를 나눠준다. worker는 정해진 budget 내에서 결과 파일을 생성하고 Root에게 요약/증거 경로를 반환한다. 중앙 queue가 lease를 관리하며, 모든 연구 worker는 읽기 전용 공통 규칙 버전을 사용한다. 경기마다 단일 공식 writer를 둔다. 여러 에이전트의 결과를 모아 하나의 공식 경기로 섞지 않는다.

### 4. Task envelope (문서상 계약)

```json
{
  "task_id":"QA-VICTORY-001",
  "phase":"P2",
  "kind":"review",
  "scope":"승리 조건 명세 및 fixture 검토",
  "read_allow":["rules/","tests/fixtures/victory/"],
  "write_allow":["harness/reviews/QA-VICTORY-001.md"],
  "expected":"원본 case 근거와 경계 테스트 검토 결과",
  "blocked_on":["RULES-064"],
  "budget_ref":"approved-budget-id",
  "done_when":"검증 근거, 이슈, PASS/FAIL/BLOCKED 기록"
}
```

실제 샌드박스 권한은 파일 정책·도구 allowlist로 강제한다. envelope는 권한 설정의 대체물이 아니다. 사용 가능한 도구 스키마를 먼저 확인하고 지원되지 않는 spawn/wait/config 명령을 꾸며내지 않는다.

### 5. 동시성 제어·스케줄링

활성 thread 한도 A, 사용 가능한 model quota Q, RAM/CPU 한도 H, 승인 작업 수 W, 동시 경기 수 M을 각각 관리한다. 실효 worker 수는 A,Q,H,W를 모두 만족해야 한다. 경기마다 최대 N개의 논리 좌석이 존재해도 실제 thread를 항상 N개 띄울 필요는 없다. 2→4→8→실측 안정 한도로 ramp-up하며 계정 제한을 넘지 않는다. queue는 `PLANNED → LEASED → RUNNING → VALIDATING → DONE` 및 `FAILED/BLOCKED/DNF/CANCELLED` 상태를 갖는다. 예약·heartbeat·fencing으로 중복 run을 방지하고 예산 경보 시 새 작업을 중단한다.

### 6. P0 확인할 기능

- 설치된 Codex 빌드/CLI 환경, 선택 가능한 Astra model ID와 추론 설정; 실제 지원되는 agent 도구와 per-session 동시성/깊이.
- 샌드박스 및 per-seat 정보 격리, agent 상태 저장·재개, 구조화 응답, 모델 호출량 계측·시간 제한.
- SDK/exec 지원 및 설치판 문서, 파일/프로세스 제한, 계정의 승인된 quota. Codex root가 대기 중에도 로컬 runner를 유지할 수 있는지 소규모 테스트.
- 불가능한 기능은 blocker로 기록하고 격리·순차 실행·작은 batch 등 지원 가능한 범위로 재설계한다. 실제 한도를 우회하는 구성을 제공하지 않는다.

### 7. Root 관리 원칙

Root는 개발 시 조율자, 플레이 시 심판·스케줄러다. 공식 경기에서 양 진영 정보를 보는 Root가 전략 조언을 제공하면 독립 플레이가 훼손되므로 금지한다. 게임 엔진/검증기와 도구 접근 정책을 독립된 소프트웨어 경계로 구현한다. 평가 중 코드 수정 금지. 실험을 수행하고 실제 로그로 완료를 보고하는 것은 향후 Codex 작업이며, 이 문서의 계획이 해당 기능이나 실험 실행을 보증하지 않는다.

## 결과

이 문서는 검토 기준을 정의한다. 관측 결과와 미실행 항목은 [RQ3](research/RQ3.md) · [RQ5](research/RQ5.md)에 구분해 기록한다.

## 한계

사용할 수 있는 기능은 실행 시점에 다시 확인한다.

## 재현과 근거

[연구 색인](README.md) · [검증 자료](../harness/README.md) · [문서 작성 지침](STYLE.md)
