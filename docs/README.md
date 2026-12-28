# CNA-AI 연구 색인

논문에 쓸 주장을 아래 질문에서 찾고, 해당 문서의 **재현과 근거**에서 단계별 결과 파일까지 따라간다. 설계 명세는 방법을 설명하며, 시행 여부와 수치는 해당 버전의 실험 기록에서 확인한다.

## 연구 질문과 증거 수준

| ID | 주제 | 상태 | 단계 | 성공 조건 |
|---|---|---|---|---|
| [RQ1](research/RQ1.md) | 규칙 충실도와 독립 재생 | PARTIAL | P0~P4 | G1·G2·G7 |
| [RQ2](research/RQ2.md) | 인원수와 직책 분할 | NOT_RUN | P5~P8 | G3·G4·G5 |
| [RQ3](research/RQ3.md) | 분업과 통신 비용 | NOT_RUN | P5~P8 | G3·G5·G8 |
| [RQ4](research/RQ4.md) | 조기 종료와 최소성 | NOT_RUN | P7~P8 | G6·G7 |
| [RQ5](research/RQ5.md) | 시간 가속과 병목 | NOT_RUN | P6~P9 | G5·G8·G9 |

설계와 규칙 판정 요약은 [P2-EL](../harness/land-results/EL.json)을 기준으로 한다. 이후 개발 단계는 [육상 이력](../harness/land-history.md)에서 확인한다.

[개전 전투의 연속 실행](research/RQ1.md#p2-fg-개전-전투의-연속-실행)에서는 [P2-FG](../harness/land-results/FG.json)의 이동·배정·교전·포로 인계를 FA~FF의 단계별 기록과 비교했다.

RQ1의 재현성 검증은 [BF-03](../harness/build-log.md#bf03-20261228), [P2-AC](../harness/build-log.md#ac-recursive-20261228), [P2-AD~EX](../harness/build-log.md#ad-ex-20261228), [P2-EY~FA](../harness/build-log.md#ey-fa-20261228), [P2-FB~FE](../harness/build-log.md#fb-fe-20261228) 순서로 읽는다. AD~EX에서 확인한 BF 호출 추적의 버전 차이는 이전 판정을 유지한다. EY~FA에서는 훈련·접경·접근을, FB~FE에서는 첫 교전의 배정부터 포로 인계까지 독립적으로 검산했다.

`PARTIAL`은 제한된 표본에서 관측이 있다는 뜻이며 `NOT_RUN`은 해당 질문의 정식 실험 전이라는 뜻이다.

## 검증 자료를 읽는 순서

| 단계 | 확인한 범위 | 해석할 때의 주의점 |
|---|---|---|
| [P0](../harness/p0/decisions-2026-12-14/scope.json) | 판본·권리와 개발 범위 | 비공개 검토 권한과 공개 범위를 분리한다. |
| [P1-A~D](../archive/p1/p1-synthetic/evidence/README.md) | 합성 코어 시험 45건 | 원본 전체를 적재한 경기가 아니다. |
| [P1-R1~R13](../archive/p1/README.md) | 원본 표본과 판정 이력 | [R13 심사](../archive/p1/p1-r13/README.md) 당시 개발 표본은 통과했고 원본 확정은 부분 판정이었다. |
| [P2-A~AC](../archive/p2/README.md) | 초기 육상 실험 | [공개 시험](../harness/build-log.md#public-tests)과 로컬 회귀 모집단을 따로 센다. |
| [P2-AD 이후](../harness/land-history.md) | 육상 통합 및 단계별 검증 | 단계 JSON의 `passing`은 누적치다. 단계 간 합산을 피한다. |
| [BF-03 재검증](../harness/regression/BF-03-20261228.json) | P1·P2-A~AC 44개 묶음의 1,778건 재실행 | 기존 시험의 재현 결과다. 신규 시험 수에 더하지 않는다. |
| [P2-AC 전체 재귀 검증](../harness/regression/P2-AC-recursive-20261228.json) | P2-A~AC 29개 단계와 AC 경로 88개 | 대표 사례 66개와 순서 비교 경로 22개를 구분한다. |

## 설계 명세

| ID | 주제 | 단계 | 관련 연구 |
|---|---|---|---|
| [S01](01-project-design.md) | 설계 범위와 연구 단위 | P0~P9 | [RQ1](research/RQ1.md) · [RQ2](research/RQ2.md) · [RQ3](research/RQ3.md) · [RQ4](research/RQ4.md) · [RQ5](research/RQ5.md) |
| [S02](02-rules-and-provenance.md) | 출처와 판본 | P0~P4 | [RQ1](research/RQ1.md) |
| [S03](03-system-architecture.md) | 시스템 구성 | P1~P6 | [RQ1](research/RQ1.md) · [RQ5](research/RQ5.md) |
| [S04](04-rule-engine.md) | 규칙과 상태 전이 | P1~P4 | [RQ1](research/RQ1.md) |
| [S05](05-player-topology.md) | 인원과 역할 배치 | P5 | [RQ2](research/RQ2.md) · [RQ3](research/RQ3.md) |
| [S06](06-agent-policy.md) | 좌석 정책 | P5~P6 | [RQ2](research/RQ2.md) · [RQ3](research/RQ3.md) |
| [S07](07-search-and-coverage.md) | 탐색 범위 | P7 | [RQ4](research/RQ4.md) |
| [S08](08-speedrun-protocol.md) | 기록 심사 | P7 | [RQ4](research/RQ4.md) · [RQ5](research/RQ5.md) |
| [S09](09-experiment-design.md) | 통계 설계 | P6~P8 | [RQ2](research/RQ2.md) · [RQ3](research/RQ3.md) · [RQ4](research/RQ4.md) · [RQ5](research/RQ5.md) |
| [S10](10-performance-budget.md) | 비용과 처리량 | P0·P6~P8 | [RQ3](research/RQ3.md) · [RQ5](research/RQ5.md) |
| [S11](11-data-and-replay.md) | 재현 자료 | P1~P9 | [RQ1](research/RQ1.md) · [RQ4](research/RQ4.md) · [RQ5](research/RQ5.md) |
| [S12](12-observer-ui.md) | 관전과 보고 | P9 | [RQ2](research/RQ2.md) · [RQ5](research/RQ5.md) |
| [S13](13-validation.md) | 독립 검증 | P0~P9 | [RQ1](research/RQ1.md) · [RQ4](research/RQ4.md) |
| [S14](14-codex-orchestration.md) | 실행 환경 | P0·P5~P8 | [RQ3](research/RQ3.md) · [RQ5](research/RQ5.md) |
| [S15](15-sources-and-risks.md) | 출처와 위험 | P0~P9 | [RQ1](research/RQ1.md) |
| [S16](16-research-deliverables.md) | 논문과 공개 자료 | P8~P9 | [RQ1](research/RQ1.md) · [RQ2](research/RQ2.md) · [RQ3](research/RQ3.md) · [RQ4](research/RQ4.md) · [RQ5](research/RQ5.md) |
| [S17](17-rule-coverage-register.md) | 규칙 범위 | P0~P4 | [RQ1](research/RQ1.md) |

## 논문용 인용 기록

한 관측값에 한 행을 부여한다. 예를 들어 [P2-EK](../harness/land-results/EK.json)의 484건(`RQ1-P2-EK-02`)은 총 3,168개(`RQ1-P2-EK-01`) 조합에서 발생한 표와 본문의 차이다. 최초 배치 수나 수리 시도 수를 분모로 사용하면 결과가 달라진다.

[주장별 근거표](research/evidence.csv) · [작성 지침](STYLE.md) · [연구 양식](../templates/STUDY.md) · [검증 기록](../harness/README.md) · [프로젝트](../README.md)
