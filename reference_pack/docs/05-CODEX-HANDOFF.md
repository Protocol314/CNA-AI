# Codex P0 실행 지침

기존 `AGENTS.md`, `PLANS.md`, `docs/02-rules-and-provenance.md`, `docs/15-sources-and-risks.md`, `docs/17-rule-coverage-register.md`를 유지하고 이 reference pack을 보조 지침으로 읽는다.

## 시작 프롬프트

> 기존 CNA-AI 프로젝트의 P0 원본 자료 수집을 실행하라. reference_pack/README.md 및 SOURCE_INDEX.md, manifest/sources.json을 읽고 `python reference_pack/tools/reference_manager.py audit`로 로컬 파일 현황을 확인하라. 자료가 없거나 접근 권한이 확인되지 않으면 사용자에게 해당 원본 링크 및 필요한 권한을 명시하고 BLOCKED 처리하라. 원본 확보 후 표지·페이지·판본을 검토하고 원본/공식 정오표/커뮤니티 자료의 권위를 구별하라. 독립 작업자로 지도, OA, 초기 배치, 공통 및 진영별 표, 항공, 군수, 정오표, 증원·철수, 승리 조건을 분담하라. 각 결과에는 파일 SHA-256과 페이지/case를 기록하고 독립 재검토를 거쳐야 한다. 원본 자료 및 OCR은 .local 내부에 저장하고 Git에 추가하지 말라. 값을 추정하거나 기존 기획서의 가정으로 원본을 대체하지 말라. 승인된 자료로만 strict profile을 동결하라.

## 서브에이전트 분업

| 작업 | 생산자 | 검증자 |
|---|---|---|
| 문서 획득·판본·해시 | source librarian | provenance auditor |
| 정오표 | errata extractor | independent rules reviewer |
| 지도 | hex/hexside extractor | adjacency reviewer |
| 초기 Axis/CW | 별도 OOB workers | 독립 진영별 reviewer |
| 장비·증원 | characteristics/arrival workers | cross-table reviewer |
| 공통표·항공·군수 | 별도 case/table workers | domain reviewers |
| 시나리오 통합 | scenario compiler | independent fixture validator |

각 worker는 서로 다른 파일에 결과를 작성한다. 한 명의 통합 담당자가 병합하고, `review_status`를 직접 검사한다. AI는 원본을 수정하지 않고 판독 불가능한 값은 unresolved로 제출한다. 수백 에이전트 활용 여부는 실제 실행 한도와 예산에 따라 결정한다.

## P0 완료 기준

- 필요한 핵심 파일 10개 또는 동일 내용을 완전하게 포함하는 대체본을 확보한 뒤 파일별 검토 승인. 분리 시나리오 PDF가 없더라도 원본 Air Rules의 동일 절 전체를 확인해 substitution을 승인할 수 있다.
- 원본 파일과 정오표가 정확한 판본이며 전체 페이지와 표가 보존됨. 모든 핵심 데이터가 원본 페이지와 연결됨.
- OA 누락, 지도 수정, 초기 배치와 증원 충돌, 모호한 규칙을 해결하거나 명시적 BLOCKED 처리.
- 권리 확인 및 공개/비공개 경계 유지. source lock, coverage, fixture, reviewer 승인 완료.

`audit`의 FILE_PRESENT만으로 P0 완료가 아니다. 미해결 핵심 데이터가 있으면 전체 경기와 스피드런의 strict 기록을 승인하지 않는다. 단축·합성 fixture에서 개발하는 경우 synthetic/noncanonical로 구분한다.
