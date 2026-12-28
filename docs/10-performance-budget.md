# S10 · 시간 가속·컴퓨팅 비용·실행 규모

| 유형 | 관련 단계 | 연구 질문 |
|---|---|---|
| 설계 명세 | P0·P6~P8 | [RQ3](research/RQ3.md) · [RQ5](research/RQ5.md) |

## 연구 질문

실행 비용과 소요 시간을 어떻게 분해하는가?

## 자료와 방법

호출, 계산, 대기, 저장 시간을 재고 동시 실행에 따른 중첩을 표시한다.

### 시간 가속 모델

시뮬레이션 시간이 흐르는 속도는 실제 경과 시간과 독립이다. CNA는 턴제 게임이므로 무화면 실행에서 별도 대기나 시간 배율을 넣지 않는다. 합법적 자동 단계는 최대 처리율로 진행하고 AI 의사결정 창에서는 응답을 기다린다. 관전 UI의 1x/10x/100x/최대 속도는 리플레이 표시 속도일 뿐 실제 룰 집행 속도에 영향을 주지 않는다.

'사람이 한 번 생각할 동안 AI가 수만 번 생각한다'는 것은 연구 동기이지 확인된 처리량이 아니다. 규칙 계산이나 정형 rollout은 매우 빠를 수 있지만 Astra 호출은 큐, 추론, 토큰, I/O, 에이전트 간 통신에 의해 제한된다. 하나의 게임에서 다음 상태에 의존하는 단계는 수백 에이전트를 붙여도 직렬 부분이 남는다.

### 계측 모델

- `T_match`: 한 경기의 실측 RTA. Critical path의 엔진/모델/통신/저장/대기 시간을 span으로 측정한다.
- `D`: 모델 판단이 필요한 결정 창 수, `r`: 창당 평균 호출 횟수, `L`: 호출 평균 실제 지연, `p_eff`: 실제 병렬화 효율. 단순화된 모델의 총 호출은 `D*r`이고 AI 시간 하한은 대략 `D*r*L/p_eff` 또는 직렬 critical path 중 큰 값이다. 실측으로 보정한다.
- `T_batch >= max(total_cpu_work / effective_cores, total_model_work / effective_concurrency, critical_path)`; queue 및 I/O 추가.
- Amdahl: 직렬 비율 s, 병렬 자원 P라면 이론상 `speedup <= 1/(s+(1-s)/P)`; 네트워크와 스케줄링은 더 느리게 만든다.

### 가정 기반 민감도 예시 (예측 아님)

111턴 캠페인에서 작전 단계당 전체 경기 기준 평균 LLM 호출을 10회로 **가정**하면 333×10=3,330회이다. 초기/종료 외 추가 호출은 여기서 제외했다. 호출당 평균 5초이고 모두 직렬일 경우 16,650초(4.625시간), 20초라면 18.5시간이다. 실제 호출 수와 지연은 미확인이다. 이 예시를 목표 SLA 또는 모델 처리량으로 해석하지 않는다.

| 가정 RTA/경기 | 2,704경기 직렬 | 유효 동시 경기 10 (이상적) |
|---:|---:|---:|
| 5분 | 225.33시간 | 약 22.53시간 |
| 30분 | 1,352시간 | 135.2시간 |
| 4시간 | 10,816시간 | 1,081.6시간 |

비용 모델: `C = sum(input_tokens*price_in + output_tokens*price_out + cached_tokens*applicable_price + tool_fees) + host_cost`. 단가는 동일 단위(예: 100만 토큰당 가격)로 정규화하고 런타임의 실제 청구 규칙을 우선한다. 캐시 토큰을 input과 이중 계상하지 않는다. Codex 구독 한도와 API 청구는 별도이며 잔여 크레딧이나 수백 에이전트 사용 권한을 추정하지 않는다. 현재 가격은 이번 문서에서 정하지 않는다.

### 동시성 확대 프로토콜

1. P0에서 실제 모델 목록, seat 격리 가능 여부, Codex spawn 지원·한도·tooling을 검증한다.
2. 1경기/2좌석 → 10좌석의 순차 multiplex 또는 실제 동시 실행 → 독립 경기 병렬 2/4/8... 단계적으로 확대. 각 단계의 p50/p90 RTA, queue wait, errors, tokens/s, RAM/CPU/disk를 비교한다.
3. 안정된 처리량에서만 batch 규모 확대. 물리 활성 agent와 누적 agent tasks 및 논리 seat 수를 별도 기록한다. 목표 누적 100~300개 task는 비동시 기준이다.
4. 제한에 걸리면 backoff, 작업 큐 일시정지 또는 사용자가 승인한 범위 내에서 축소한다. 추가 세션으로 서비스 한도를 우회하지 않는다.

### 예산 컨트롤러

실험당 `max_wall_time`, `max_model_calls`, `max_tokens`, `max_search_nodes`, `max_concurrent_matches`, `max_active_workers`, `max_disk_bytes`, `max_retries`, `max_cost`를 설정한다. 모든 항목을 승인하기 전 대량 작업 금지. 실측 가격이 불확실하면 비용 하드캡을 보장할 수 없으므로 보수적 토큰/호출 한도를 먼저 설정한다. per-run 및 전역 예산 예약으로 동시 oversubscription 방지. 80%에서 경고, 100%에서 새 호출·작업 중지 및 상태 checkpoint. 원본 승리 조건을 인위적으로 변경하지 않는다.

### 최적화 순서

(1) rule-only CPU benchmark, (2) heuristic 정책 full run, (3) Astra decision budget 파일럿, (4) observation delta/compression (원본 관측 유지), (5) 안정적인 결정 배치, (6) snapshot·캐시·독립 병렬화, (7) 필요시 네이티브 확장. 정책을 자동화/축소하여 더 빨라진 경우 별도 policy로 분류한다. 모델 호출이 실제 수행되지 않은 Heuristic/Compiled 결과를 Astra native 경기로 보고하지 않는다.

## 결과

이 문서는 검토 기준을 정의한다. 관측 결과와 미실행 항목은 [RQ3](research/RQ3.md) · [RQ5](research/RQ5.md)에 구분해 기록한다.

## 한계

가정에 따른 민감도 수치를 측정 결과로 인용하지 않는다.

## 재현과 근거

[연구 색인](README.md) · [검증 자료](../harness/README.md) · [문서 작성 지침](STYLE.md)
