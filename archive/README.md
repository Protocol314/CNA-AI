# 이전 단계 보관소

[연구 색인](../docs/README.md) · [검증 자료](../harness/README.md) · [재현 절차](../land/VERIFICATION.md)

| 구분 | 내용 | 검증 자료 |
|---|---|---|
| [P1](p1/README.md) | 합성 코어, 원본 표본과 편제 대조 | [P1-R13 판정](p1/p1-r13/README.md) |
| [P2-A~AC](p2/README.md) | 통합 전 육상 모듈과 시험 | [공개 시험](../harness/build-log.md#public-tests) |
| [P2-AD 이후](../land/) | 현재 육상 모듈 | [통합 이력](../harness/land-history.md) |

이전 단계의 ID는 그대로 사용한다. 과거 기록의 `p1-*/`와 `p2-*/`는 각각 `archive/p1/`와 `archive/p2/` 아래에서 찾는다. 개별 문서에 적힌 실행 예시는 작성 당시 경로를 사용한다. 현재 재현은 위 절차를 따른다.

문서 개편 직전의 [기준 트리](https://github.com/Protocol314/CNA-AI/tree/70e661992caf1e3d54be7aadc83ebf963006fcf0)와 [경로 이관 기록](../harness/layout-v1.json)을 함께 보존한다. 비공개 원본이나 개별 판독은 배포하지 않는다.

## 이전 시험을 재현할 때

공개된 P2-A~AC 시험은 저장소 루트에서 `python -I -B -X utf8 tools/archive_tests.py`로 실행한다. 이전 공개 코드 일부는 현재 육상 모듈에서도 참조하므로 보관소의 경로를 유지한다.

비공개 입력을 가진 로컬 환경에서만 [준비 도구](../tools/prepare_history.py)를 사용한다. 이 도구는 Git에서 제외된 `archive/.local/history/`에 당시 코드와 문서를 복사하고, 기존 `reference_pack/.local/`의 검증 입력은 하드 링크로 연결한다. 링크는 원본과 같은 파일을 가리킨다. 이 경로에서는 조회와 검증만 수행하고 파일 내용이나 속성을 변경하지 않는다. 준비에는 기준 커밋이 포함된 Git 이력과 하드 링크를 지원하는 같은 볼륨이 필요하다.
