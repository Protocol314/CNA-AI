# P1-R11 · 3순위 판독과 선행 보류 재심

> 단계 보고 · [연구 색인](../../../docs/README.md) · [검증 자료](../../../harness/README.md) · [현재 재현 절차](../../../land/VERIFICATION.md)
>
> 상태와 실행 예시는 작성 당시 기준이다.

[판정 기준](DESIGN.md) · [152건 원장](../../../harness/p1/r11-2026-12-15/dispositions.csv) · [검증 결과](../../../harness/p1/r11-2026-12-15/result.json) · [독립 검토](../../../harness/reviews/P1-QA-013.md)

3순위 15건 중 범위 내 지지 9건, 분리 2건, 별도 수정 없음 2건, 프로필 한정 2건이다. 필드 제안 4개는 미적용이다. 1순위 재심 21건의 지지 8건, 분리 10건, 보류 3건을 유지했다. 152개 참조의 미판독은 0건이며, 우선순위별 미승인은 32·64·15건이다. R9까지 적용한 비공개 22건 26곳을 유지한다.

## 로컬 재검사

비공개 원본과 선행 봉인본이 있는 작업 폴더에서 실행한다. 검사에 Python 3.14를 사용하며 pages는 기존 로컬 PyMuPDF가 필요하다. 독립 검사기는 이전 검증기를 해시로 확인한 뒤 호출하고 새 단계를 별도로 검산한다.

```powershell
python -I -B -X utf8 p1-r11/cli.py test
python -I -B -X utf8 p1-r11/cli.py pages
python -I -B -X utf8 p1-r11/cli.py audit
python -I -B -X utf8 p1-r11/cli.py verify --anchor 107ded60bbea4d91410f2ffefb233c961333ce2834a5f27151f27adf12e8658e
python -I -B -X utf8 harness/p1/r11-2026-12-15/verify.py
```

비공개 폴더는 `reference_pack/.local/p1-r11/review-011/`이다. seal은 신규 경로만 허용한다. 성공 0, 시험 실패 1, 인수 오류 2, 근거·경로·봉인 오류 5다. 변경 시 새 버전을 사용한다. 정식 실행은 BLOCKED이고 H01~H06을 유지한다.
