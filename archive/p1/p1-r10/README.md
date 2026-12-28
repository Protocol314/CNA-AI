# P1-R10 · 2순위 64건의 범위 판정

> 단계 보고 · [연구 색인](../../../docs/README.md) · [검증 자료](../../../harness/README.md) · [현재 재현 절차](../../../land/VERIFICATION.md)
>
> 상태와 실행 예시는 작성 당시 기준이다.

[판정 기준](DESIGN.md) · [152건 원장](../../../harness/p1/r10-2026-12-15/dispositions.csv) · [검증 결과](../../../harness/p1/r10-2026-12-15/result.json) · [독립 검토](../../../harness/reviews/P1-QA-012.md)

R7의 2순위 68건 중 R8에서 이미 검토한 4건을 제외했다. 41건의 한정 근거를 확인하고 23건의 조건을 분리했다. 25개 참조의 39개 후보는 설명형 변경안과 문자·표기 후보를 포함한다. 모두 미승인이고 그대로 치환할 수 없다. R9 적용 22건 26곳은 유지한다. 후속 검토는 3순위 15건과 R8 재심 21건이다.

## 로컬 재검사

비공개 원본과 선행 봉인본이 있는 작업 폴더에서 실행한다. 검사에 Python 3.14를 사용하며 pages는 기존 로컬 PyMuPDF가 필요하다. 독립 검사기는 이전 검증기를 해시로 확인한 뒤 호출하고 새 단계를 별도로 검산한다.

```powershell
python -I -B -X utf8 p1-r10/cli.py test
python -I -B -X utf8 p1-r10/cli.py pages
python -I -B -X utf8 p1-r10/cli.py audit
python -I -B -X utf8 p1-r10/cli.py verify --anchor 47acda7a037875918259bad595636d2e4b0fd0952786eebafb6c12c2c19039ee
python -I -B -X utf8 harness/p1/r10-2026-12-15/verify.py
```

비공개 폴더는 `reference_pack/.local/p1-r10/review-010/`이다. seal은 신규 경로만 허용한다. 성공 0, 시험 실패 1, 인수 오류 2, 근거·경로·봉인 오류 5다. 변경 시 새 버전을 사용한다. 정식 실행은 BLOCKED이고 H01~H06을 유지한다.
