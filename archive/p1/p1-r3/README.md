# P1-R3 · 비공개 자료 대조 도구

> 단계 보고 · [연구 색인](../../../docs/README.md) · [검증 자료](../../../harness/README.md) · [현재 재현 절차](../../../land/VERIFICATION.md)
>
> 상태와 실행 예시는 작성 당시 기준이다.

결과 (비공개) · [검증 기록](../../../harness/reviews/P1-QA-005.md) · [계약과 판정](DESIGN.md)

작업 디렉터리 최상위에서 Python 3.14 표준 라이브러리로 실행한다. P0 근거, AP-01, 합성 코덱, R1·R2의 고정된 로컬 자료와 R3 비공개 판독본이 필요하다. 외부에서 파일을 받지 않는다.

```powershell
python -I -B -X utf8 p1-r3/cli.py test
python -I -B -X utf8 p1-r3/cli.py audit
python -I -B -X utf8 p1-r3/cli.py verify --anchor 1aee0ea4822661165452a189613eee5b419ce895d56659e685ed46aa1760b551
```

- `test`는 합성 반례와 로컬 통합 시험을 실행한다. `audit`은 원본에서 다시 계산해 집계와 매니페스트 해시를 출력한다. `verify`는 지정한 해시 및 보관함 파일 구성과 바이트까지 검사한다.
- `seal`은 최초 작성용 관리 명령이다. 고정된 경로에 이미 보관했으므로 반복 실행할 필요가 없다. 기존 경로에 덮어쓰지 않는다. 정상 종료는 0, 시험 실패 1, 인수 오류 2, 근거·보관 오류 5다.
- [출처](lineage.py)는 R2의 외부 해시에서 코드와 근거를 검증하고 추가 자료인 counters 권한과 해시를 확인한다. [일정](identity.py), 첫 대상 (비공개), [지도](joins.py), [정오표](catalog.py)를 [검토본](package3.py)으로 통합한다. 수동 판독의 진위는 독립 감사로 점검한다. 해시 검사만으로 판독 정확성을 보장하지 않는다.
- 제한 자료는 `reference_pack/.local/p1-r3/`에만 둔다. [기본 파일 해시](readers.json)와 추가 W·R 판독 해시는 각각 lineage.py와 markers.py에서 고정한다. 보관본 review-003의 roster.json은 두 판독과 ID·날짜·사건·보류, maps.json은 50개 지점과 38행, errata.jsonl은 94개 비교 기록, first_subjects.jsonl은 26개 미연결 표기, review.json은 출처와 검토 범위를 담는다. manifest.json은 빌드와 산출물을 고정한다.
- 입력을 추가할 때는 새 회차를 발급한다. 관측 슬롯을 재사용하지 않는다. 기존 해석을 바꾸더라도 실물 ID가 확인되기 전에는 참조 ID를 실제 개체 ID로 사용하지 않는다. 원본·표·판독본 공개와 배포는 제외한다.
