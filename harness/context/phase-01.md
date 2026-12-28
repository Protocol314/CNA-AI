# P1-A~D 합성 자료 기반 개발 결과

> 작업 범위 · [연구 색인](../../docs/README.md) · [검증 자료](../../harness/README.md) · [현재 재현 절차](../../land/VERIFICATION.md)
>
> 상태와 실행 예시는 작성 당시 기준이다.

2026-12-14 KST · **DEV-SLICE 통과** · 45/45 · P1의 원본 자료 적용과 전체 캠페인은 미실행

가상 구역 2곳과 개체 3개로 접수, 검증, 정산, 기록, 재생 경로를 검증했다. P0의 범위 결정 (비공개) 이후 사용자가 P1-A~D 개발을 지시했다. 합성 자료만 사용하는 독립 경로를 만들고 기존 P0 판정과 원본은 그대로 보존했다. 실제 시나리오·경기·AI 좌석·탐색은 실행하지 않았다.

[실행 방법과 입력 계약](../../archive/p1/p1-synthetic/schemas/protocol.md) · [설계 결정](../../archive/p1/p1-synthetic/schemas/ADR-001.md) · [독립 검토](../reviews/P1-QA-001.md) · [45건별 시험 기록](../../archive/p1/p1-synthetic/evidence/tests.jsonl) · [변경 기록](../build-log.md)

## 구현과 검수

| 작업 | 결과 | 확인한 내용 |
|---|---|---|
| P1-A | 6/6 | [출처 검사](../../archive/p1/p1-synthetic/src/cna_data/contracts.py). 신뢰 기준 고정, 빈 값·중복 키·프로필 및 출처 위조 거부 |
| P1-B | 8/8 | [프로토콜](../../archive/p1/p1-synthetic/src/cna_core/protocol.py)과 [단일 작성자](../../archive/p1/p1-synthetic/src/cna_core/engine.py). 분수 보존, 같은 버전의 동시 제출, 과거 버전·중복·무권한 거부와 난수 비소비 |
| P1-C | 16/16 | [참조 검사](../../archive/p1/p1-synthetic/src/cna_data/references.py). 경계 별칭·대칭 인접, 순환·이중 등장 차단, 철수 후 복귀 보존 |
| P1-D | 15/15 | [저장](../../archive/p1/p1-synthetic/src/cna_core/archive.py)·[독립 재생](../../archive/p1/p1-synthetic/src/cna_core/replay.py)·[CLI](../../archive/p1/p1-synthetic/src/cna_core/cli.py). 체크포인트 재생, 해시를 다시 만든 변조, 이중 오류, 저장 실패와 덮어쓰기 거부 |

## 보존한 시연

[p1-ad-001](../../archive/p1/p1-synthetic/evidence/p1-ad-001/manifest.json)은 고정 시드 17의 프로토콜 시연이다. [명령 10건](../../archive/p1/p1-synthetic/evidence/p1-ad-001/events.jsonl) 중 5건을 승인했다. 거부 5건의 사유는 버전 경과·소유자 불일치·금지 동작·중복 ID·비인접 대상이다. 거부 시 상태 해시가 유지됐으며 승인 5건만 난수를 소비했다. [4번째 기록 직후](../../archive/p1/p1-synthetic/evidence/p1-ad-001/checkpoint.json)의 승인 이력을 복원했을 때 5번째 요청의 중복도 검출됐다.

[검증 결과](../../archive/p1/p1-synthetic/evidence/verify.json)에 전체 재생·체크포인트 재생·엔진 재개 세 가지 최종 상태 해시가 일치한다. 정산은 엔진에서 Fraction, 검증기에서 1/3 단위 정수로 독립 계산했다.

| 비교 항목 | SHA-256 |
|---|---|
| 별도 보존할 매니페스트 기준값 | `fbd4bc2e462d264b1e98369575642ae3c25fdc71730013ffba44f6bb548ecd66` |
| 최종 상태 | `95bf8c824fa31accef505ddeea45c0db8eae9af2d628985e1e4eeb2582c0700e` |
| 최종 기록 | `89b651f52ee7a325f8eb3efd62e9f1deb50b73fa82a718597f65b04cc9147e2c` |
| [23개 파일의 검사 목록](../../archive/p1/p1-synthetic/evidence/checksums.sha256) | `27836a3ae1b03df118162d0db41397a3ac8459cf34f041a57d76fb59a11979b2` |

프로젝트 루트에서 다음 두 명령으로 기존 기록을 변경하지 않고 재현한다.

```powershell
python -I -B -X utf8 p1-synthetic/src/cna_core/cli.py test
python -I -B -X utf8 p1-synthetic/src/cna_core/cli.py verify p1-ad-001 --anchor fbd4bc2e462d264b1e98369575642ae3c25fdc71730013ffba44f6bb548ecd66
```

## 적용 한계

- 이번에 정한 1/3 전송량, 이진 표식, 구역·개체 ID, 최대 256행과 시드 17은 독립 합성 시험의 선택값이다. 원본 규칙 커버리지와 승리 가능성은 평가하지 않았다.
- 체크포인트 복구는 확정된 기록 내부에 한정한다. 파일별 배타 생성과 동기화, 불완전 기록 거부는 검사했다. 실행 도중 장애 복원·다중 호스트 잠금·실제 사용자 인증은 미검증이다.
- 자료와 검증 코드를 함께 수정할 수 있는 환경에서는 외부에 보존한 기준 해시가 필요하다. 공유 작업공간의 좌석 격리는 UNRESTRICTED다. 호출자의 로컬 신원은 신뢰 경계에 둔다.
- [H01~06 및 승인 범위](../p0/decisions-2026-12-14/scope.json)는 유지한다. 다음 원본 기반 작업 전에는 사용 범위와 미결 해석, 실제 전사 자료를 따로 확인해야 한다. FULL-STRICT·FULL-ADJUDICATED·경쟁 기록은 모두 차단 상태다. P2는 시작하지 않았다.
