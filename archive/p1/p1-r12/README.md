# P1-R12 · 지도·편제·표식·사건의 비공개 통합

> 단계 보고 · [연구 색인](../../../docs/README.md) · [검증 자료](../../../harness/README.md) · [현재 재현 절차](../../../land/VERIFICATION.md)
>
> 상태와 실행 예시는 작성 당시 기준이다.

[판정 기준](DESIGN.md) · [152건 원장](../../../harness/p1/r12-2026-12-15/dispositions.csv) · [검증 결과](../../../harness/p1/r12-2026-12-15/result.json) · [독립 검토](../../../harness/reviews/P1-QA-014.md)

판정 이력을 보존한 비공개 색인이다. 지도 접합부 240행과 내부 공통변 1개를 구분했다. 편제 1,033행에서 기본 1,011행을 표식과 연결하고 별칭 16행 및 대상 미지정 6행을 따로 보존했다. 표식은 특수 3개 포함 1,014개다. 일정표 315행에서 인용된 사건 519건과 행 없는 근거 6건을 합쳐 525건을 유지한다.

저장본에서 `seams.csv`는 행별 최근 판정, `positions-*.csv`는 편제와 실물의 대응, `timeline-*.csv`는 시점과 선행 사건을 보여 준다. JSONL의 `subjects`는 개체 키로 편제 행·표식·사건을, `rulings`는 정오표 ID로 전사·후보·심사 이력을 찾는 색인이다. 152건 원장의 선행 해시는 R6까지 검산하고 별도 심사 목록은 R7의 120건에 한정했다. `proposals` 44곳은 모두 미승인이다. 실전 상태와 전체 지도는 아직 구성하지 않았다.

## 로컬 재검사

비공개 원본과 선행 봉인본이 있는 작업 폴더에서 실행한다. 검사에 Python 3.14를 사용하며 pages는 기존 로컬 PyMuPDF가 필요하다. 독립 검사기는 이전 검증기를 해시로 확인한 뒤 호출하고 새 단계를 별도로 검산한다.

```powershell
python -I -B -X utf8 p1-r12/cli.py test
python -I -B -X utf8 p1-r12/cli.py pages
python -I -B -X utf8 p1-r12/cli.py audit
python -I -B -X utf8 p1-r12/cli.py verify --anchor d0fb7907b74a6abcf42ba4b2c354273850534382a351fe3e1a820254688a025e
python -I -B -X utf8 harness/p1/r12-2026-12-15/verify.py
```

비공개 폴더는 `reference_pack/.local/p1-r12/review-012/`이다. seal은 신규 경로만 허용한다. 성공 0, 시험 실패 1, 인수 오류 2, 근거·경로·봉인 오류 5다. 변경 시 새 버전을 사용한다. 정식 실행은 BLOCKED이고 H01~H06을 유지한다.
