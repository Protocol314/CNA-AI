# S09 · 실험 계획 및 통계 방법

| 유형 | 관련 단계 | 연구 질문 |
|---|---|---|
| 설계 명세 | P6~P8 | [RQ2](research/RQ2.md) · [RQ3](research/RQ3.md) · [RQ4](research/RQ4.md) · [RQ5](research/RQ5.md) |

## 연구 질문

배치와 정책에 따른 차이를 어떻게 추정하는가?

## 자료와 방법

배치와 시드를 짝짓고 표본 수, 제외 기준, 중단 조건을 사전에 기록한다.

### 단계별 실험 매트릭스

| 단계 | 모집단 | 제안 작업 수 | 통과 및 확대 기준 |
|---|---|---:|---|
| E0 | 합법성·기본 룰 fixture, mini scenario | 규칙당 필요한 테스트 | strict 필수 규칙 VERIFIED, 중대 결함 없음 |
| E1 | 9개 인원수 대표 배치, 같은 baseline | 9×2 seed=18 | 각 N 정상 또는 원본 조기 종료와 replay 검증 |
| E2 | 25개 인원 배치, 대표 직책 분할 | 25×2 정책×3 seed=150 | 동일 프로필/조건, 실패율과 계측 보고 |
| E3 | 9개 대표 배치 + 홀수 진영 교환 | 13×2 정책×5 seed=130 | Astra-Direct 및 Astra-Search의 독립 검증 및 비용 파일럿 |
| E4 | 2,704개 직책 분할 | 최소 2,704 경기; 3 seed이면 8,112 | 모든 조합의 실행 여부 집계, 비용 승인 없으면 층화 표본 |
| E5 | 상위 후보 + 미확인 strata | 사전 등록한 search budget | 부문별 최선 기록/검증/탐색 커버리지 |
| E6 | 독립 holdout 비교 | 파일럿 기반 표본 수 | 과적합·운 영향을 점검, 통계 불확실성 공개 |

E1의 9개 대표 배치는 각 N에 대해 하나의 방향을 선택한 smoke set이며 불균형 N은 E2/E3에서 진영을 교환한다. E3의 13개는 2,4,6,8,10의 균형 5개 + 3,5,7,9의 두 방향 8개. E2의 2 정책은 `Heuristic`과 `Astra-Direct`를 양 진영에 각각 적용한 동형 경기 집합이다. E3는 양 진영 동일 Astra 정책의 Direct/Search 비교이다. E4는 예산에 따라 baseline 우선, native Astra 전 조합 목표 별도 표시. 위 수량은 설계안이지 실측 완료 수가 아니다.

### 대조군 및 독립 변수

- 기준: RandomLegal 및 Heuristic (동일 규칙, 동일 합법 API), Astra-Direct, Astra-Search, 선택적 CompiledPolicy.
- 인원수·진영별 인원 비율·역할 분할·정책 등급·정보 프로토콜·고정 예산 vs 좌석별 예산·모델 ID/버전·seed.
- 규칙과 초기 상태는 고정. 원본 모듈 조합 및 하우스룰 변경은 비교 실험의 별도 층으로만 진행.
- N을 바꿀 때 팀별 총 추론 예산을 동일하게 맞춘 주 실험과 좌석당 동일 예산의 확장 실험을 분리. 통신·응답 처리·검색에 사용한 전체 토큰/시간을 계상한다.
- 불균형 배치 (A,C)와 (C,A)를 같은 seed cohort에서 비교. 양 진영의 규칙과 시작 조건이 비대칭이므로 단순 mirror가 동일 경기라고 가정하지 않는다. 같은 seed로 시작해도 서로 다른 사건이 생기면 RNG 소비 순서가 달라질 수 있다. 필요시 사건별 안정 ID RNG를 사용하되 그것이 원본 난수 분포와 독립성을 바꾸지 않는지 검증하고 protocol 버전을 남긴다.

### 사전 등록 및 실행

`experiment_id`, hypothesis, profile hashes, population, topology IDs, policy pairing, seed train/validation/test 구분, metric definitions, budget, exclusion criteria, expected N, stop rule, analysis plan을 동결한다. 예산이 너무 적으면 사전 등록 strata에 의해 균형 샘플링하고 일부 성적 좋은 조합만 몰아서 실행하지 않는다. 평가 결과를 본 뒤 변경한 조건은 새 experiment_id로 관리한다.

학습/탐색 seed, 튜닝 seed, 최종 검증 seed는 겹치지 않는다. 모든 실패/중단과 fallback을 기록한다. 고정 모델 설정에서도 정책의 비결정성을 고려해 반복 측정한다. 모델 변경 시 과거 로그로 reproducible replay를 할 수 있어도 같은 AI 행동 생성이 재현된다고 주장하지 않는다.

### 핵심 통계

| 지표 | 단위/정의 |
|---|---|
| completion | VALID terminal / 전체 등록 경기; 정상, 조기, 무승부 구분 |
| win/draw/loss | 진영별 결과, 무승부 따로 보고; DNF 분모 공개 |
| IGT | 최초 유효 terminal event의 GT/OS/phase, 검열값 구분 |
| RTA | median/p90, 유효 경기와 DNF까지의 경과 모두 보고 |
| compute | 호출·토큰·노드·CPU 시간·peak RAM·스토리지 |
| coordination | 메시지 수/토큰, stale/reject, 대기 지연, 역할 간 제안 충돌 |
| rule fidelity | 검증 case/적용 case, strict 미해결 수 |
| speedup | 참조 1,500h/RTA (추정 기준) + 실제 baseline 대비 비율 |

승률에는 Wilson 95% 구간 또는 bootstrap(독립 seed 단위)과 표본 수를 표시한다. paired cohort는 paired bootstrap 등으로 seed 상관을 고려한다. 반복 측정이 충분할 때만 N·진영·정책·예산·분할의 효과를 회귀로 추정한다. 수천 개 조합의 순위를 공개할 때 선택 편향/다중 비교를 고려하고 상위 조합을 holdout에서 재평가한다. DNF를 삭제한 생존자 편향을 피하며 시간 분석에서 censoring을 분리한다. 표본이 적으면 탐색적 결과로만 제시한다.

### 완료의 정의

2~10 각 프로필 최소 한 경기, 25개 인원 배치의 기준/AI 비교, 정적 2,704개 전수 목록, 실제 완료/미완료 수, 부문별 속도런 증거. E4 native Astra 모든 조합 실현은 별도의 budget gate이며 부족할 경우 미달 항목을 명시한다. 스피드런 탐색에서 상대방을 약화시키거나 시드를 바꾼 실험은 별도 결과표를 사용한다.

## 결과

이 문서는 검토 기준을 정의한다. 관측 결과와 미실행 항목은 [RQ2](research/RQ2.md) · [RQ3](research/RQ3.md) · [RQ4](research/RQ4.md) · [RQ5](research/RQ5.md)에 구분해 기록한다.

## 한계

파일럿과 본 실험을 분리하고 중단 사례를 보존한다.

## 재현과 근거

[연구 색인](README.md) · [검증 자료](../harness/README.md) · [문서 작성 지침](STYLE.md)
