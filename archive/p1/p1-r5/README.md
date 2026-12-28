# P1-R5 · 원본 충돌 검토본

> 단계 보고 · [연구 색인](../../../docs/README.md) · [검증 자료](../../../harness/README.md) · [현재 재현 절차](../../../land/VERIFICATION.md)
>
> 상태와 실행 예시는 작성 당시 기준이다.

판정 보고서 (비공개) · [과업과 기준](DESIGN.md) · [독립 검토](../../../harness/reviews/P1-QA-007.md) · [결과 집계](../../../harness/p1/r5-2026-12-14/result.json)

Python 3.14 표준 라이브러리로 저장소 루트에서 실행한다. 기존 비공개 원본 및 R1~R5 판독 파일이 필요하다. 모두 읽기 전용 명령이다.

```powershell
python -I -B -X utf8 p1-r5/cli.py test
python -I -O -B -X utf8 p1-r5/cli.py test
python -I -B -X utf8 p1-r5/cli.py audit
python -I -B -X utf8 p1-r5/cli.py verify --anchor 08fb470b8c28654e6f86c5f6c4e44fb3a9dd2baebdaabc0c0c6a139cb5d2b8d5
python -I -B -X utf8 harness/p1/r5-2026-12-14/verify.py
```

- [입력](source5.py)은 R4 매니페스트와 코드를 먼저 확인하고, R4를 재구성해 원본·판본·권한과 의존 관계를 다시 확인한다. [판독 해시](readers.json)는 reference_pack/.local/p1-r5 아래의 비공개 파일 5개를 고정한다.
- [검토본](package5.py)은 원행과 관측값을 보존하고 개체 (비공개), [지도](seams5.py), 일정 (비공개), 정오표 (비공개) 순서로 적재한다. 각 행의 ID는 해당 테이블 범위에서 유일하다. 기존 사건·표기·실물의 참조는 review-004의 ID다. 시점은 [GT, OS]로 정규화한다.
- [보관](vault5.py)은 JSONL을 64KiB 이하로 나누고 단계별 해시를 앞 단계에 연결한다. audit은 메모리에서 재구성한다. verify는 명시한 SHA-256과 디렉터리 구성 및 파일 내용을 비교한다. 최초 기록 전용 seal은 이미 사용했다. 기존 review-005를 덮어쓰지 않는다. 종료값은 성공 0, 시험 실패 1, 인수 오류 2, 무결성 오류 5다.
- [별도 검사](../../../harness/p1/r5-2026-12-14/verify.py)는 프로젝트 모듈을 불러오지 않고 봉인본, 원행 연결과 집계를 대조한다. 검토본 수정이 필요하면 다음 번호를 사용한다.

## 읽는 법

| 테이블 | 해석 |
|---|---|
| entities / entries | 여덟 건의 추가 판정 및 전체 색인. 원래 at, 상위 일정 observed_schedule, 판정 시점 review_time을 구분한다. reader_note는 검토자 메모이며 판정은 rule을 따른다. |
| edges | 33·34·01 세 지점. Y는 해당 번호 확인, N은 무번호, C와 O는 닫힘과 열림, L·S·M은 육지·바다·혼합, ?는 판독 보류다. pair는 번호 비교이며 location_candidate는 두 새 판독이 지지한 닫힌 대응 쌍이다. |
| arrivals / schedule / links | 초기·도착·배속·교체와 철수·복귀를 구별한다. predecessors는 인쇄 일정상 선행 근거, context_only는 본부나 전체의 선행 근거로 채택하지 않은 관련 사건이다. |
| contexts / scopes | 한 행에 속한 제외와 집합 조건을 보존한다. row_exclusions는 행 전체의 참조 목록이다. 자동 상속, 임의 순서 대응과 선택은 금지한다. |
| errata / checks | P0 참조별 이전 판정과 승인 보류 사유, 원문 선행값을 비교하는 제한된 시험이다. 대상 키와 원래 값을 검증하며 결과는 메모리에서만 반환한다. |

개인용 전사·변환·로컬 검증 범위다. 원본 및 비공개 산출물의 공개·배포를 허용하지 않는다.
