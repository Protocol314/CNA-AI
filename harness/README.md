# 검증 자료 색인

[연구 색인](../docs/README.md) · [육상 검증 절차](../land/VERIFICATION.md) · [운영 체크리스트](OPERATIONS.md)

## 판정과 증거

| 범위 | 해설 | 결과와 독립 검토 |
|---|---|---|
| P0 | [초기 조사](context/phase-00.md) | [범위 결정](p0/decisions-2026-12-14/scope.json) · [검토](reviews/P0-QA-004.md) |
| P1 | [합성 코어와 원본 표본](../archive/p1/README.md) | [결과](p1/r13-2026-12-15/result.json) · [검토](reviews/P1-QA-015.md) |
| P2-A~AC | [이전 모듈](../archive/p2/README.md) · [개발 기록](build-log.md) | [AC 결과](p2/ac-2026-12-17/result.json) |
| P2-AD 이후 | [단계별 이력](land-history.md) · [심사 기준](../land/GATE.md) | [단계 JSON](land-results/) · [검토](../land/REVIEW.md) |
| BF-03 재검증 | [보관소 이관 후 회귀 검증](build-log.md#bf03-20261228) | [공개 집계](regression/BF-03-20261228.json) · [기준 기록](land-results/BF.json) |
| P2-AC 전체 재귀 검증 | [분할 실행과 선행 기록 대조](build-log.md#ac-recursive-20261228) | [공개 집계](regression/P2-AC-recursive-20261228.json) · [기준 기록](p2/ac-2026-12-17/result.json) |
| P2-AD~EX 분할 검증 | [12개 구간과 BF 버전 비교](build-log.md#ad-ex-20261228) | [공개 집계](regression/P2-AD-EX-20261228.json) · [기준 기록](land-results/EX.json) |
| P2-EY~FA 분할 검증 | [단계별 재현과 독립 재생](build-log.md#ey-fa-20261228) | [공개 집계](regression/P2-EY-FA-20261228.json) · [기준 기록](land-results/FA.json) |
| P2-FB~FE 분할 검증 | [전투 배정·손실·포로 인계 대조](build-log.md#fb-fe-20261228) | [공개 집계](regression/P2-FB-FE-20261228.json) · [기준 기록](land-results/FE.json) |

## 수치 확인

공개 시험과 로컬 대조의 입력 범위가 다르다. 단계 JSON의 `added_tests`는 신규 시험 ID이며, `passing`은 그 시점의 누적 통과 수다. `local`에는 로컬에서 관측한 요약이 담긴다. [논문용 근거표](../docs/research/evidence.csv)는 인용할 관측값과 JSON 항목을 연결한다.

## 경로 변경과 재현

[이관 기록](layout-v1.json)은 P2-EK 직후 문서와 실행 경로가 바뀐 파일의 이전 및 이후 SHA-256을 연결한다. [검사기](land_check.py)는 당시 단계의 해시를 확인하고 이 변경을 적용한 뒤 다음 단계의 기록을 차례로 읽는다. 기존 단계의 JSON과 판정값을 유지한다. P0 등 이전 시점의 문서 해시는 [당시 보관된 파일](../archive/README.md)을 기준으로 확인한다.
