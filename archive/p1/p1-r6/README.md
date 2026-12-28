# P1-R6 · 원본 대조와 정오표 처분

> 단계 보고 · [연구 색인](../../../docs/README.md) · [검증 자료](../../../harness/README.md) · [현재 재현 절차](../../../land/VERIFICATION.md)
>
> 상태와 실행 예시는 작성 당시 기준이다.

판정 보고서 (비공개) · [152개 참조 판정표](../../../harness/p1/r6-2026-12-14/approval-review.csv) · 지도 20행 (비공개) · [QA](../../../harness/reviews/P1-QA-008.md) · [작업 계약](DESIGN.md)

저장소 루트에서 아래 명령을 실행한다. 로컬 원본과 기존 검토본이 필요하다. 기본 검증은 Python 3.14 표준 라이브러리만 사용한다. 모든 명령은 읽기 전용이다.

```powershell
python -I -B -X utf8 p1-r6/cli.py test
python -I -O -B -X utf8 p1-r6/cli.py test
python -I -B -X utf8 p1-r6/cli.py audit
python -I -B -X utf8 p1-r6/cli.py verify --anchor 50e72fb7067c53d275fe996b8eae8c72097398b2cbd3e687e9ea0f5bc538431f
python -I -B -X utf8 harness/p1/r6-2026-12-14/verify.py
```

기존 PyMuPDF와 Pillow가 있는 판독 환경에서만 아래 명령으로 원본 JPEG의 측정값을 재생성해 비교할 수 있다. 원본을 수정하지 않는다.

```powershell
python -I -B -X utf8 p1-r6/measure.py
```

## 자료를 해석하는 기준

1. [입력 검사](source6.py)에서 R5 앵커와 코드, 원본 파일 10개와 권한표를 대조한다. 비공개 입력은 reference_pack/.local/p1-r6의 C·M·R·E에 있다. [외부 교차자료](sources.json)는 공개 자료의 위치와 검토 메모다. 실행 중 인터넷에 접속하지 않는다. reprints에서 같은 원본을 재수록한 별책 20면을 구별한다.
2. 개체·일정 (비공개)의 identities와 members는 기존 ID를 보존한다. project_parent_at은 프로젝트에서 상위 편제가 도착한 시점이다. individual_at을 채우지 않는다. relations의 events를 R5의 arrivals 및 schedule에 연결한다. 후속 시나리오 배치와 실재 연혁은 새로운 일정의 입력이 아니다.
3. [지도](borders6.py)는 R5에서 닫힌 두 쌍과 무번호 네 행을 제외한 20행을 검사한다. 지도 CSV의 east_01은 C가 닫힌 윤곽, O가 스캔상 열린 외곽, ?가 판독 보류다. root의 네 문자는 서쪽 33·34, 동쪽 01·02 번호 판독 여부다. 개별 Y는 해당 관측자가 숫자를 읽었다는 뜻이다.
4. [정정 판정](clearance.py)은 참조 152개와 기존 선행값 19곳을 연결한다. local_approved가 1인 행은 고정 입력에서 지정 범위의 전사 비교만 허용한다. CSV의 positions는 기존 변경 후보 수다. 승인되지 않은 후보도 포함된다. linked는 양방향 관련 조항이며 linked에 있는 항목까지 승인하지 않는다.
5. [통합](package6.py)과 [봉인](vault6.py)은 네 단계 해시와 64KiB 이하의 조각으로 비공개 기록을 보존한다. audit은 메모리에서 재구성하고 verify는 저장본과 외부 해시를 함께 확인한다. 이미 실행한 seal은 새 폴더 전용이며 기존 review-006을 덮어쓸 수 없다. CLI 종료값은 성공 0, 시험 실패 1, 인수 오류 2, 무결성 오류 5다.

## 제한된 승인

검토 프로필은 R6-PRIVATE-TRANSCRIPTION이다. 승인 입력은 변경 위치, 출처와 대상 해시, 기초 문맥, 영향 범위, 심사 의견, 승인 집합과 선행값에 묶인다. 배치 내 어느 한 위치가 누락되거나 기존 사용 기록과 겹쳐도 거절한다. preview의 seen은 동일한 기록의 위치 키·대상·작업 ID·참조 ID를 담은 집합이다. preview 자체는 이력을 영속화하지 않는다.

원본과 검토본을 변경하는 적용 명령은 제공하지 않는다. 원자료나 규칙의 정식 승인, 외부 배포, 플레이 권한은 이 검토본으로 얻을 수 없다.
