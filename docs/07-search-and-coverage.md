# S07 · 모든 가짓수에 대한 탐색 및 커버리지 설계

| 유형 | 관련 단계 | 연구 질문 |
|---|---|---|
| 설계 명세 | P7 | [RQ4](research/RQ4.md) |

## 연구 질문

후보 경로의 품질과 탐색 범위를 어떻게 설명하는가?

## 자료와 방법

초기 상태와 예산을 고정해 탐색기별 방문 범위와 잘림 조건을 기록한다.

### 완전 탐색의 정확한 의미

CNA는 고정된 역사 캠페인과 유한하게 모델링할 수 있는 규칙 구조를 가지지만, 합법적인 의사결정·순서·확률 결과의 결합은 막대한 게임 트리를 만든다. 각 결정 창에 평균 b개 선택이 있고 깊이가 d라고 단순화하면 경로 수는 b^d에 비례한다. 예를 들어 b=10, d=333이면 10^333이다. 이 값은 CNA의 실제 branching factor나 깊이를 측정한 것이 아니라 333회의 작전 단계마다 단 한 번 선택한다고 과소 단순화한 설명용 예시이다. 실제로는 더 많은 결정 창과 확률 사건이 있으며 반복 행동의 유한성은 원본 제약을 검증해야 한다.

따라서 '모든 가짓수'는 서로 다른 세 층으로 분리한다.

| 층 | 전수 목표 | 검증 |
|---|---|---|
| C1 | 인원·진영 배치 25개, 고정 역할 분할 2,704개 | 정확 열거 및 hash 비교 |
| C2 | 승인된 유한 실험 조합: 분할×정책×시드×규칙 프로필 | manifest에 정의한 작업 ID를 전수 수행 또는 미수행 보고 |
| C3 | 게임 내 전체 법적 행동/난수/전략 경로 | 전체 보장 불가. 제한 탐색에서만 정확 증명, 그 밖에 커버리지 측정 |

C2의 완료는 C3의 완전 탐색을 의미하지 않는다. 각 경기의 실제 AI 의사결정만 실행하며 같은 토폴로지로 여러 경기 생성이 가능하다.

### 탐색 모드

1. **Rule exhaust:** 축소 fixture 또는 제한된 깊이에서 모든 합법 명령/난수 결과 열거. 메커니즘 결함 탐색 및 증명 용도.
2. **Policy sweep:** 역할 분할과 고정된 정책/seed 집합 전수 실행. 통계적 연구의 주력.
3. **Rollout:** 허용된 관측과 belief model에서 후보 시뮬레이션. 모델 판단을 줄이기 위해 동결 heuristic 사용 가능.
4. **Beam/best-first:** 속도런 후보 및 특정 유한 목적함수 탐색. 버린 분기·한계·heuristic 버전 기록.
5. **MCTS/ISMCTS:** 확률 사건을 표본화하며 제한 관측에서 후보 품질 추정. 상대 정책을 명시하고 정보 집합을 지키며 모델 평가 결과로 실제 RNG를 예측하지 않는다.
6. **Exact bounded search:** 범위, 시작 상태, 합법 행동 완전성, 난수 모델, terminal 정의를 고정한 소규모 탐색. BFS/Dijkstra/증명 가능한 lower bound를 사용하고 pruning 근거를 보존한다.
7. **Policy evolution:** 평가 전 훈련용 seed에서 정책 후보 생성 및 경쟁. 검증 seed는 별도이며 결과를 보고 나서 정책을 변경한 경우 새로운 연구 라운드.

### 게임 트리 구조

Node key는 최소한 ruleset/scenario hash, phase/turn, 전체 게임 상태, 남아 있는 행동/반응권, 누적 점수와 점유 지속 기록, 난수 상태(완전정보 연구에서만), 정책/정보 상태가 결과에 영향을 주는 경우 그 정보까지 포함한다. 동일 맵만 가지고 중복 상태로 판단하지 않는다. transposition table은 같은 미래 가능성이 증명되는 경우만 exact 부문에 사용한다.

난수 사건은 chance node, 행동은 player/decision node로 다룬다. 반응은 별도 단계. 상대가 협력할 때의 최단 경로, 고정 상대를 상대할 때의 최단 경로, 최악의 상대에도 보장되는 최단 승리는 전혀 다른 질문이다. 스피드런 부문을 구별하고 보장형에는 상대 전략과 모든 필요한 확률 분기를 포함한 증거가 있어야 한다.

### 탐색 비용 절감

- 독립 rollout 및 경기 seed를 여러 worker에 할당. 같은 경기 내 명령은 직렬 처리.
- 행동 공간을 완전한 생성기와 parameter validator로 표현. 후보 상위 K만 탐색할 때 `pruned/incomplete` 표시.
- 불변 state snapshot과 copy-on-write, phase prefix reuse, 안전한 상태 hash dedup.
- 탐색을 미리 정의한 목표/깊이/노드/시간/토큰/저장 한도에 맞춰 중지. 예산 소진은 증명 실패가 아니라 `BOUNDED` 결과이다.
- 탐색 worker는 시험 시드에 접근할 수 없다. 평가에서 oracle 또는 precomputed future 결과를 숨겨 사용하지 않는다.

### 커버리지 지표

`topology_enum / 2704`, `topology_valid_run / 2704`, `allocation_valid / 25`, `planned_cells_completed / planned_cells`, `verified_rule_cases / applicable_cases`, `visited_decision_types / defined_decision_types`, `unique_state_hashes`, `unique_prefixes_by_depth`, `expanded_nodes`, `generated_edges`, `pruned_edges`, `chance_samples`, `duplicate_hit_ratio`, `terminal_outcomes`, `failure_type`, `seed_count`를 저장한다. 전체 경로의 분모를 모르면 백분율로 보고하지 않는다. 방문 상태 수는 실제 유일 전체 상태 수에 대한 비율이 아니다.

### 기록 증명의 등급

- `OBSERVED`: 실제 유효 경기 또는 독립 검증된 경로.
- `BEST_KNOWN`: 동결된 탐색 범위 내 발견 최상 기록. 최소성 미증명.
- `EXACT_BOUNDED`: 명시된 작은 범위 전체의 완전 탐색과 증명.
- `GLOBAL_PROVEN`: 전체 모델에 대한 합법성/상대/확률/하한 증명이 존재할 때만. 일반 연구 목표에서 달성을 보장하지 않음.

각 탐색 report에는 branch order, 목적함수, 정책/난수 가정, cutoff, worker 수, 벽시계, 확장 노드, 메모리/비용, 최상 후보와 독립 replay 결과를 포함한다.

## 결과

이 문서는 검토 기준을 정의한다. 관측 결과와 미실행 항목은 [RQ4](research/RQ4.md)에 구분해 기록한다.

## 한계

제한 탐색으로 전체 경로의 최소성을 주장할 수 없다.

## 재현과 근거

[연구 색인](README.md) · [검증 자료](../harness/README.md) · [문서 작성 지침](STYLE.md)
