# DEV-SLICE 검증 자료

> P1-A~D · [검증 색인](../../../../harness/README.md) · [문서 이관 기록](../../synthetic-docs.json) · [당시 문서](https://github.com/Protocol314/CNA-AI/blob/70e661992caf1e3d54be7aadc83ebf963006fcf0/p1-synthetic/evidence/README.md)

이 폴더에는 캠페인 기록이 없다. 합성 자료로 검증한 명령·응답 예제와 체크포인트, 단위 시험 결과만 보관한다.

- [시연 기록](p1-ad-001/events.jsonl) 한 줄은 처리 순번, 호출 주체, 명령, 판정 코드, 상태 전후 해시 및 직전 기록 해시를 묶는다. 거부 행은 event가 비어 있다.
- [체크포인트](p1-ad-001/checkpoint.json)는 4번 명령 직후의 상태·기억한 ID·난수 인덱스와 기록 끝을 저장한다.
- [매니페스트](p1-ad-001/manifest.json)는 빌드와 프로필, 고정 테스트 시드, 각 행 및 체크포인트의 식별값을 보관한다. 마지막에 생성한다.
- [시험 결과](tests.jsonl)와 [재생 결과](verify.json)는 제출 시점의 관측값이다. 재검사 시 [보고서](../../../../harness/context/phase-01.md)에 기록한 기준 해시를 사용한다.

같은 이름으로 새 기록을 작성할 수 없다. 불완전한 디렉터리도 재사용하지 않는다. 로컬 파일의 편집 권한은 따로 격리하지 않았다. 디렉터리 밖에서 신뢰할 수 있는 기준값을 보존해야 한다.
