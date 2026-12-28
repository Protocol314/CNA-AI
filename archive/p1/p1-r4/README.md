# P1-R4 · 양측 지상 편제 비공개 적재

> 단계 보고 · [연구 색인](../../../docs/README.md) · [검증 자료](../../../harness/README.md) · [현재 재현 절차](../../../land/VERIFICATION.md)
>
> 상태와 실행 예시는 작성 당시 기준이다.

결과 (비공개) · [계약](DESIGN.md) · [QA](../../../harness/reviews/P1-QA-006.md) · [집계](../../../harness/p1/r4-2026-12-14/result.json)

저장소 최상위에서 Python 3.14 표준 라이브러리로 수행한다. 기존 P0~R3 자료와 비공개 전사본이 필요하다. 별도 설치나 원격 접근은 없다.

```powershell
python -I -B -X utf8 p1-r4/cli.py test
python -I -B -O -X utf8 p1-r4/cli.py test
python -I -B -X utf8 p1-r4/cli.py audit
python -I -B -X utf8 p1-r4/cli.py verify --anchor 00267c6142378a57a337d9055f3806c7fcf11111e52a73fe9d26a48a6b024972
```

- [source4.py](source4.py)는 R3 외부 앵커와 빌드, 원본 권한과 해시를 재검사한다. [readers.json](readers.json)의 11개 전사·연결 파일과 추가 판정 1개는 별도 해시로 고정했다. 원본 경로는 reference_pack/.local/p1-r4 아래다. 추가 검토 시 새 회차를 사용한다.
- roster4.py (비공개)는 자료 위치와 대상 식별자를 분리한다. review4.py (비공개)는 대응 후보와 잔여 판정을 비교한다. package4.py (비공개)는 단계별 참조를 검사한다. [vault4.py](vault4.py)는 64KiB 이내의 JSONL 조각을 기록한다.
- audit은 메모리에서 재구성한다. verify는 외부 해시, 파일 구성과 내용을 모두 비교한다. seal은 이미 사용한 최초 기록 전용 명령이다. review-004 경로 재사용을 거절하고 매니페스트를 마지막에 확정한다. 종료값은 성공 0, 시험 실패 1, 인수 오류 2, 무결성 오류 5다.

## 적재 순서와 사용 범위

1. subjects, oa에서 표·인쇄 행·보충 참조를 구분한다. locator는 출처, PDF 면, 그 면의 묶음 순서, 묶음 안의 행이다. 모두 1부터 세며 0은 묶음 자체다. OA 원시 표기는 OS/GT, 정규화 시점은 [GT, OS]다.
2. rows는 출처·면·열·열 내 순번, mentions는 한 행 안의 대상 순번을 추가한다. collectives는 무기명 집합, 선택, 범위 및 관계 보류다. history의 direct가 있으면 그 본부만 지목한다. superseded_by는 집계 제외다. 배속과 교체는 별도 종류다.
3. faces는 회전 없는 PDF면·행·열 기준이다. 두 판독과 재판독 근거를 구분한다. edges와 corrections에는 잔여분만 넣는다. decisions4는 추가 날짜 대조이며 R3 판정은 review.json의 dates에 남긴다.
4. entries는 OA를 기준으로 정리한 개체별 색인이다. exceptions는 D07의 초기 소속 예외다. INDEXED는 판독 근거를 찾을 수 있다는 뜻이다. OA_ONLY에서 소속, 활성 상태, 초기 위치를 파생하지 않는다. 모든 단계에서 정식 엔진 입력은 차단한다.
