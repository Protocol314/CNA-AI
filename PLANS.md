# PLANS - Codex 구현 마일스톤 및 승인 게이트

[연구 색인](docs/README.md) · [검증 자료](harness/README.md) · [운영 계약](AGENTS.md)

## 진행 상태

P0의 개발 범위를 결정했고 [P1 표본 심사](archive/p1/p1-r13/README.md)를 통과했다. 원본 전체 확정은 보류 중이다. [P2-BG 심사](land/GATE.md) 이후에도 [육상 검증](harness/land-history.md)을 진행하고 있다. P3~P9는 후속 계획이다. 아래 표의 완료 조건과 실제 달성 여부를 구분한다.

## 단계별 의존성

| Phase | 범위 | 주요 산출물 | 선행 |
|---|---|---|---|
| P0 | 출처, 권리, 환경, 비용·격리 검증 | source manifest, rule inventory, capability report, 승인된 scope/stack/budget | 없음 |
| P1 | 원본 규칙 명세·엔진 기반 | 규칙 레지스트리, data schema, hex graph, state/RNG/event kernel | P0 |
| P2 | Land 및 시나리오/종료 | 육상 규칙, 초기 상태, phase graph, 승리 predicate | P1 |
| P3 | Logistics | 공급·운송·항만·정산, 통합 규칙 | P2 |
| P4 | Air 및 Full 통합 | 항공 상태·임무·정비, 전체 phase graph, Full Campaign | P3 |
| P5 | 좌석/역할/AI adapter | 2~10인, 2,704 열거, 제한 관측, 팀 통신 | P1; P4 후 정식 통합 |
| P6 | 정식 경기 운영 및 독립 replay | queue, checkpoint, verifier, baseline 및 Astra 파일럿 | P4/P5 |
| P7 | 탐색·스피드런 | 탐색기, 부문별 기록 심사, exact bounded search | P6 |
| P8 | 대규모 실험 | E1–E6, 승률/시간/비용·coverage | P7; 예산 재승인 |
| P9 | 관전 및 최종 보고 | UI, 결과/검증 공개 패키지 | P6 기반 UI, P8 최종 보고 |

## P0 - 원본·실행 가능성 조사

목표: 기술 및 데이터 의존성의 검증. 작업 분담: SPI 자료/정오표, 데이터 인벤토리, 권리, Codex 설치 기능, 실행 예산/환경, 유사 프로젝트 조사. 원본을 직접 확보해 hash·판본·규칙 및 표의 전체 목록을 만든다. 실제 Codex Astra 선택·spawn, 좌석 정보 격리, 명령 출력, 동시성/사용량의 작동을 작은 테스트로 확인한다. 원본 관련 검증되지 않은 부분을 무단 복제하지 않는다. Gate: 사용자가 확인 가능한 원본 확보 상태, 라이선스/공개 방침, 실행 가능한 모델/도구, 비용/리소스 상한, 해결 우선순위, 승인된 기술 스택. 원본 핵심 자료/격리가 확보되지 않았다면 해당 strict/competitive 부문은 BLOCKED. 개발 가능한 부분을 표시한다.

## P1 - 데이터 및 결정론적 코어

목표: versioned state, 정확한 수치 연산, RNG, 이벤트·명령 계약, 지도·편제 importer. 작업 분담: schema, provenance, immutable state/RNG, map, parser, QA. 선행 완료: P0 인벤토리 및 설계 승인. 테스트: hash 안정성, replay test vector, map 좌표/인접·경계, 수치 보존, 불법 명령/중복 처리. Gate: 작은 fixture에서 state transition과 독립 재생, 추적 가능한 원본 ID. 규칙 표 일부만 확인된 경우 그 부분만 개발하되 strict 미충족 상태 명시.

## P2 - Land 및 승리 모듈

목표: 원본 Land phase/이동·전투·편제·증원 등 전체 적용 범위와 §64 predicate 구현. Phase graph의 결정 창, 반응 및 auto 단계 명세. 최초 fixture → failing test → 구현 → 리뷰 → replay. 단축 시나리오를 테스트로만 사용. Gate: Land 모듈 검증 및 모듈 결합 전환점 명세; 전체 게임 승리 predicate의 원본 경계 테스트. 실제 Full Strict 완주로 보고 금지.

## P3 - Logistics

목표: 물자 단위·수송·생산·기상·특수 조건·정산·정보 규칙. 군수 전환은 원본의 대체/추가 단계에 따라 graph로 연결한다. Gate: 표·소비·보급의 edge fixture와 source reviewer 승인, 상태 보존·수송 예약 충돌·정산 및 Land 통합 테스트. 원본 수치 불명확 시 차단. 약식/정식 규칙 혼용 금지.

## P4 - Air 및 FULL-STRICT 통합

목표: 기체·조종사·시설·항공 임무·정비, Land+Air+Logistics 결합 시퀀스, GT1 시작 전체 캠페인 및 종료. Gate: 모든 적용 원본 case와 표의 verified registry, 초기 OOB hash, 정상 111턴 종료 fixture/조기 승리 fixture, 모듈 상호작용 및 독립 검증. 전체 경로 도달 가능성은 실제 경기로 따로 확인한다. P0~P4의 규칙 정확성 실패 시 대규모 연구로 넘어가지 않는다.

## P5 - AI 좌석 및 인원수 프로필

P1 이후 interface 및 열거기를 병렬 작업 가능. 역할·권한과 원본 visibility, 25개 인원 배치, 2,704 canonical role partitions, policy API, 팀 통신, Astra adapter. Gate: 열거 수치·중복 검증, N=2와 N=10 포함 각 N의 권한/관측 fixture, 실제 Astra 응답과 거절 시험, seed/파일 차단, 고정 역할 맵. 지원되지 않는 기능은 runtime 보고서에 반영. P4 완료 후 full integration.

## P6 - 경기 운영·독립 검증

목표: job queue, runner, checkpoint/resume, resource budget, event store, independent verifier, baseline smoke와 Astra E1/E2 파일럿. Gate: 9개 N 각각 valid terminal, 일부 원본 정상 111턴 또는 검증용 fixture, 정식 기록 replay 일치, 실패·fallback 계측, 비공개 접근 차단, 실제 호출/비용·처리량 보고. G3의 Astra 정식 경기가 baseline에 의해 충족되지는 않는다. 예산 때문에 모두 달성하지 못하면 PARTIAL.

## P7 - 탐색·기록

목표: policy sweep, 제한 rollout, beam/MCTS, bounded exact solver, 후보 증거 및 리더보드. 정식 블라인드·known seed·협력 TAS 구분. Gate: 작은 완전 탐색 benchmark의 정답 대조, oracle 격리, 검증된 유효 경기 기록, 최소성 등급, 실제 시간/IGT 분리, 중단 기준. 조기 승리 미발견도 정직한 결과이다.

## P8 - 대규모 연구

실행 순서: E1/E2 → E3 → E4 역할 전수 목표 → E5 속도런 후보 → E6 holdout. 각 확대 시 budget 및 안정된 처리량 확인. 전체 25개 배치와 2,704개 정적 열거, 실제 정식 경기 매트릭스의 진행 상황을 별도 보고한다. 각 실험은 사전 동결된 manifest에 따른다. 예산이 허락할 때 native Astra로 각 2,704개 조합을 최소 1회 실행. 미달일 경우 계획/완료/미실행·실패 표와 원인. 최소성 미증명 기록에 `BEST_KNOWN` 이외 표현 사용 금지. 모델 변경 시 새로운 cohort.

## P9 - 관전·보고

목표: 읽기 전용 dashboard 및 replay, 통계·기록 보고서, 출처·해석·권리·실행 결과 재현 패키지. UI는 P6 이후 일부 병렬 개발 가능. Gate: 실제 logs만 표시, 2~10인 가시성, 룰/리플레이 해시 일치, 독립 검증, 결과/실패·한계·출처·예산 명시. 공개/배포 승인 별도.

## 단계별 공통 운영 규칙

각 단계 시작: read-only preflight, 변경 계획/파일·비용·test plan, 승인. 진행: 작업 분할, 쓰기 범위 고정, test first, 독립 review, 통합. 종료: 실제 테스트 출력/해시/이슈, 변경 내역, 실패/차단, 승인 조건 및 다음 단계 권고. 하위 계획과 실행 기록은 `harness/context/phase-XX.md`, `harness/build-log.md`, `harness/reviews/`에 기록한다. P2-AD 이후의 검증은 [육상 이력](harness/land-history.md)에 이어 쓴다. 연구 결론이 바뀌면 [작성 지침](docs/STYLE.md)에 따라 질문별 문서와 근거표를 함께 갱신한다.
