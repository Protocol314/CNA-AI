# P1-R7 비공개 정오표 적용

> 단계 보고 · [연구 색인](../../../docs/README.md) · [검증 자료](../../../harness/README.md) · [현재 재현 절차](../../../land/VERIFICATION.md)
>
> 상태와 실행 예시는 작성 당시 기준이다.

[작업 범위](DESIGN.md) · [참조 152건](../../../harness/p1/r7-2026-12-14/dispositions.csv) · [검사 결과](../../../harness/p1/r7-2026-12-14/result.json) · [독립 검토](../../../harness/reviews/P1-QA-009.md)

R5의 기초 전사 19곳을 읽어 R6 승인 13건 14곳에만 변경을 저장했다. 적용 결과는 별도 비공개 전사본이다. PDF, 이전 봉인본, 게임 상태와 정식 규칙은 그대로다. 이번에 판정한 120건은 승인 목록에 들어가지 않는다.

## 비공개 자료가 있는 작업 폴더에서 재검사

저장소 루트에서 Python 3.14로 실행한다. 공개본만 있으면 원본 무결성 검사를 통과할 수 없다.

```powershell
python -I -B -X utf8 p1-r7/cli.py test
python -I -O -B -X utf8 p1-r7/cli.py test
python -I -B -X utf8 p1-r7/cli.py audit
python -I -B -X utf8 p1-r7/cli.py verify --anchor 932b13a912a670ea0edf83184d4204443a3233eb9e876da7eb751ddb0dd28af4
python -I -B -X utf8 harness/p1/r7-2026-12-14/verify.py
```

- `test`는 비공개 임시 경로에서 중단, 중복, 손상 반례를 시험한다. 실제 저장본에는 쓰지 않는다.
- `audit`은 입력과 프로그램을 다시 읽어 예상 해시를 구한다. `verify`는 외부 기준 해시, 본문과 파일 목록까지 비교한다. 마지막 검사는 프로그램 모듈을 가져오지 않고 R5의 값과 R6의 허용 목록에서 재생한다.
- 최초 발행은 검증된 해시를 지정해 `apply --anchor`로 마쳤다. 같은 경로에 다시 쓰는 시도는 거부한다. 파일이 빠진 경우에도 기존 폴더를 제거하거나 수정하지 않는다. 변경된 기준은 새 버전에서 다룬다.
- 정상 종료는 0, 시험 실패는 1, 인수 오류는 2, 근거·저장본 불일치와 중복 발행은 5다.

## 자료 읽는 법

`reference_pack/.local/p1-r7/`은 Git에서 제외된다. `changes.md`에서 승인 범위와 변경 전후를, `revision-007/priorities.csv`에서 120건의 근거와 다음 확인 사항을 읽는다. 최초 판독은 L·A·R, 독립 추가 대조는 B·C, 통합자가 재판정한 네 건은 adjudicated.json에 있다. 재판정은 최초 메모보다 우선한다.

| revision-007 내 자료 | 용도 |
|---|---|
| manifest.json, revision.json | 파일과 빌드 해시, 권리, 이전 판본, 차단 상태. parent_preview는 이전 R6의 미저장 시험이다. |
| transcript-001.jsonl, values.json | 19곳의 선행값·현재값과 실제 바뀐 14곳의 위치 키별 결과 |
| journal-001.jsonl | 변경 순서, 승인·선행 근거, 각 작업 직전과 직후의 해시 |
| register-001.jsonl | 152개 참조의 전후 판정과 연관 참조 |
| queue-*.jsonl | 120건의 순위, 판독 면, 근거 및 후속 조건 |
| candidates-001.jsonl | 후속 심사용 9건 12곳. 승인 및 적용 모두 0 |

`local_applied`는 해당 전사본에서만 유효하다. `related`는 검토할 연결이며 `depends_on`은 이전 기록에 명시된 필수 선행 참조다. 다른 문장, 예시, 표와 외부 프로필로 전파하지 않는다.
