# 08. CNA-AI Speedrun / Time Attack 규정

## 1. 목적과 기록 유형

원작에서 가장 빠르게 승리할 수 있는 합법적인 경로와 인간이 1,500시간에 걸쳐 처리할 것으로 추정된 캠페인을 디지털로 얼마나 빨리 처리할 수 있는지를 서로 구분해 연구한다. 공식 규칙에서 발생하는 종료만 인정하며, 기권·오류·강제 종료·동료의 협조로 만든 승리를 경쟁 부문에 포함하지 않는다. 실제 캠페인의 시간 조건을 수정하지 않는다.

| 부문 ID | 목표 | 조건 |
|---|---|---|
| EARLY-WIN-AXIS | 추축군 최단 게임 내 승리 | Full 시작, 원본 추축군 조기 승리 판정 |
| EARLY-WIN-CW | 영연방 최단 게임 내 승리 | Full 시작, 원본 영연방 조기 승리 판정 |
| FULL-111-RTA | 111턴 정상 종료까지 최소 실제 시간 | 정상 종료에 도달한 유효 경기만; 정식 조기 승리 경기 제외 |
| ANY-END-RTA | 정식 종료까지 최소 실제 시간 | 원본 조기/정상 종료, 승패 별도 태그 |
| WIN-RTA | 지정 진영의 최소 실제 승리 시간 | 유효한 승리, 패배/무승부 제외 |
| BUDGET-WIN | 승리를 위한 최소 추론 예산 | 모델/예산/정책 등급별 비교 |
| ROBUST-IGT | 상대 정책/seed 집합에 대한 빠른 승리 | 승률 하한 및 분포 사전 등록 |
| TAS-ORACLE | 고정 seed·전체 정보·사전 탐색 허용 | 별도 리더보드, 공모 허용 여부도 명시 |

111턴을 반드시 채우려는 FULL-111-RTA에서 조기 승리가 발생하더라도 엔진의 조기 종료를 무시하지 않는다. 그 경기는 ANY-END에 분류한다. 원본에서 의도적으로 조기 승리를 비활성화한 모드는 연구 변형이며 별도 레코드이다.

원본 조기 승리 판정의 구현 후보는 [S6](15-sources-and-risks.md)의 §64.71–64.72 재서술을 기준으로 다음과 같이 추적한다. Axis는 원본이 정한 도시 점유 상태를 한 전체 Game Turn 동안 유지하고 지정된 보급 연결을 만족해야 하며, CW는 GT35 이후 상대의 지정 보급 연결 부재 조건을 만족해야 한다. GT35는 CW 조기 승리의 규칙상 시간 하한 후보이지 실제 최단 승리가 아니다. §64.73–64.76의 종료 점수와 승리 등급, 점유 지속 검사, 연결 비용과 판정 시점은 원본과 정오표를 독립 확인해 확정한다. 이 문서로 원본 규칙을 대체하지 않는다.

## 2. 시간의 정의

- IGT: `(game_turn, operations_stage, phase_index, event_index)`의 사전 정의된 순서. 자동 승리 검사 event의 실제 좌표를 기록한다. 진영별 원본 조기 승리 조건이 다르므로 한 리더보드로 합치지 않는다. turn index를 단순히 실시간으로 변환하지 않는다.
- RTA: 최초 공식 경기 초기화 시작부터 검증 가능한 terminal commit까지 monotonic clock의 경과 시간. 실제 경기 중 모델 대기·queue·I/O·checkpoint·재시도 포함. 초기 설치·원본 import·정책 훈련은 제외하되 별도 전처리 시간으로 기록한다. 재개 경기는 총 활성 실행 시간과 휴지 포함 경과 시간을 둘 다 기록하며 continuous run 부문에서는 별도 분류한다.
- Engine time: validator·rule apply·auto phase가 실제 소비한 시간. AI와 병렬 작업이 겹치므로 전체 RTA와 단순 합산하지 않는다.
- Search cost: 공식 경기 전 또는 중의 확장 노드·모델 호출·토큰·CPU/GPU 시간·동시성. 이전 후보 탐색의 총비용을 공식 run 비용과 따로 표시한다.

정해진 시간 제한을 모두 소진해도 종결하지 못하면 DNF/BUDGET_EXHAUSTED이다. 종료한 경기 중 가장 짧은 기록만 보고하는 경우 분모 및 실패율을 함께 공개한다.

## 3. 상대·난수·사전 학습 규정

| 분류 | 정보·상대 조건 |
|---|---|
| Competitive Blind | seed 비공개, 원본 제한정보, 독립 상대 정책, 사전 동결, 비공모 |
| Fixed Opponent | 동결 baseline 상대, 제한정보, 별도 부문 |
| Known Seed TAS | 공개 seed/재계산·분기 허용, 사전 탐색 예산 공개 |
| Cooperative TAS | 양측 목표가 빠른 합법 종료, 비경쟁 연구용 |
| Proof Challenge | 전체 행동·난수·상대 가정과 정확 탐색 증명 필요 |

Competitive Blind의 seed는 평가 전에 독립적으로 생성하여 commitment hash만 공개한다. 사후 공개로 독립 재생할 수 있게 한다. seed를 직접 골라 기록을 반복 채택하는 것은 별도 seed-selection 부문으로 분리한다. 평가 seed에서 탐색으로 상대 정책을 학습한 뒤 재경기를 치르는 것은 새로운 정책 실험이다. 공개 seed에 대한 재현 시연과 블라인드 기록을 혼동하지 않는다.

## 4. 심사 워크플로

1. 제출 manifest 고정: ruleset, adjudication, source/data hashes, code commit, policy model/config, topology, seed commitment, opponent, hardware, concurrency/budget, timing protocol.
2. 초기 상태를 검증한 뒤 전 명령·자동 사건·주사위를 재생한다. 단계 누락·미해결 해석·불법 행동·비공개 정보 접근·fallback 여부 검사.
3. 승리 판정과 terminal IGT를 독립 검증기로 확인한다. 실시간 기록은 실행 계측 출처와 단조 시간 검증; 재생이 같은 RTA를 낸다는 보장은 없다.
4. 기록을 `INVALID`, `VALID`, `BEST_KNOWN`, `EXACT_BOUNDED`, `GLOBAL_PROVEN`으로 구분. 최소성 증명이 없으면 가장 빨리 발견된 기록일 뿐이다.
5. 동일 프로필·진영·상대·예산·하드웨어 부문에서만 비교. N별 leaderboard, 전체 leaderboard에는 비교 조건을 필수 표시한다.

## 5. 기록 증거와 금지 사항

이벤트 log hash chain, 초기/종결 snapshot hash, phase completeness, AI action/usage, 규칙 및 코드 버전, 검증 보고서, 실측 RTA, 시드 공개, 환경 정보가 필수다. 프레임 건너뛰기와 headless 실행은 허용되지만 규칙 단계 생략·시계 조작·사후 상태 편집·모델의 주사위 선택·숨은 적 정보 읽기·미검증 하우스룰 혼용은 금지한다. 기록 파일의 hash는 무결성 확인 수단이지 자체로 부정행위 방지의 충분조건은 아니다.

개인 연구용 기록에는 'CNA-AI 내부 검증 기록'이라고 표기하고, 기존 역사상 세계 최고 기록과 비교하지 않는다. 재현성, 원작의 모호성, 플레이 규약 차이를 함께 발표한다.
