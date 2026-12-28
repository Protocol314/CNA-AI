# P0 사전 검증 보고서

> 작업 범위 · [연구 색인](../../docs/README.md) · [검증 자료](../../harness/README.md) · [현재 재현 절차](../../land/VERIFICATION.md)
>
> 상태와 실행 예시는 작성 당시 기준이다.

2026-12-13 KST · P0-ROOT · **PARTIAL** · 원본 첨부 대기

[계획](../../PLANS.md)의 P0와 [첫 실행 지침](../../PROMPTS.md)을 적용했다. Astra 작업자 2명이 동시에 자료와 환경을 점검했다. 두 작업자가 공유 파일을 직접 읽을 수 있어 현 구성의 정식 블라인드 경기는 차단한다. 원본 판본과 사용 범위, P1 설계 및 예산도 확정되지 않았다.

| 판단 대상 | 결과 | 판단 근거 |
|---|---|---|
| 입력 문서 식별 | PASS | 기존 파일 24개, 118,037바이트. 루트 5개, docs 17개, 운영 지침과 템플릿 각 1개. [SHA-256 목록](../p0/inputs.sha256) |
| 출처·권리 및 V01 | BLOCKED | [자료 대조 목록](../p0/source-manifest.csv) 13항목 중 로컬 원본으로 확인한 항목 0개. 사용자가 별도 첨부 예정 |
| 규칙 충실도 G1 | BLOCKED | [조사 범위](../p0/rule-inventory.csv) 21행 모두 미확보. VERIFIED 0건, 적용 case 총수 미상 |
| Astra 조사·후속 대화 | PASS | 동시 작업자 2명, 최초 응답 2건과 후속 응답 1건. [실측 요약](../p0/capabilities.json) |
| 좌석 격리 V09 | BLOCKED | 공유 작업공간을 읽는 권한이 있어 `UNRESTRICTED` |
| P1 | 승인 대기 | 원본 목록, 기술 스택, 격리된 개발 경로 및 작업 한도 결정 필요 |
| 경기·탐색·기록 | NOT_RUN | 실행 0경기, 탐색 0노드. 순위·승률·최단 시간 산출 불가 |

## 첨부 자료 대조 순서

1. **규칙서와 정오표** - 제공된 원본을 변경하지 않고 파일별 크기와 SHA-256을 구한다. 판권면, 판본, 인쇄 쪽과 스캔 쪽, 목차와 누락면을 확인한다. [Land §4.6 색인](https://www.spigames.net/PDFv10/CNA_LandGameRules.pdf#page=11)과 [MOVES 49의 구성품 설명](https://spigames.net/MovesScans/Moves49/CNAGPM49.pdf#page=1)은 Air와 Logistics가 합본임을 뒷받침한다. [자료 목록](https://www.spigames.net/rules_downloads.htm)의 Air Rules 파일에서 두 부분의 수록 범위를 확인하고 별도 Scenarios와 중복면을 대조한다. [정오표 목록](https://www.spigames.net/errata_menu.htm)과 [1979년 9월 정오표 후보](https://www.spigames.net/db_pages/ERR_CampaignforNorthAfrica.pdf#page=1)에서 발행처·적용 판본·후속 수정 여부를 확인한다.
2. **초기 편제와 표** - 시나리오, 공통표, 양측 전용표, 기록지, 도착 일정과 편제 자료를 서로 연결한다. [Land §4.42 부근 색인](https://www.spigames.net/PDFv10/CNA_LandGameRules.pdf#page=9)도 자료 간 대조 필요성을 뒷받침한다. 책자 수와 파일 수, 개별 표 수를 따로 센다. 표의 각 셀과 단위, 각주, 경계, 정오표 적용 전후는 두 검토자가 독립 확인한다.
3. **공간과 구성품** - §4.6에서 확인한 지도 5구획, 카운터 9장·1,800개는 입수본 대조 기준 후보로 둔다. 지도 경계·별도 공간·범례와 앞뒷면 대응을 확인한다. 수량 일치만으로 완전성을 인증할 수 없다.
4. **규칙 목록** - [문서 17](../../docs/17-rule-coverage-register.md)의 19개 절 묶음과 정오표·데이터 각 1행을 원본 case와 표 단위로 세분화한다. §32·47·58의 약식 분기와 §65 해설은 적용 여부를 확인할 때까지 보류한다. §64와 그 하위 종료 조건도 원본 대조 대상이다. 충돌은 `UNRESOLVED`로 유지하고 근거·대안·영향·승인 기록을 남긴다.

두 CSV는 **조사 시점의 목록**이다. 한 파일이 여러 자료 항목을 충족하거나 한 항목이 여러 파일로 나뉠 수 있다. `source_id`는 수집 대상, `inventory_id`는 기획서 행을 식별한다. 복수 참조는 공백으로 구분한다. `qa_refs`는 [검증 계획](../../docs/13-validation.md) 번호다. 빈 해시·쪽·규칙 ID·검토자·테스트 ID는 미확인이다. 수령 후에는 원본별 기록을 새 버전으로 남겨 이 시점의 증거를 보존한다.

## 출처와 사용 범위

- [S4 게임 소개](https://www.spigames.net/campaign_for_north_africa.htm)와 [S5 보조 카탈로그](https://archive.org/details/campaign-for-north-africa)는 구성품과 서지 대조용이다. S5는 PDF 관련 메타데이터에 `invalid-jp2-headers`가 표시되어 있다. 실제 결손 여부는 미확인이다. S4의 통합본 링크는 웹 도구로 열리지 않았다.
- [S6 캠페인](https://basmith.net/cna/rules/scenarios/50-campaign-game)과 [순서](https://basmith.net/cna/rules/20-sequence-of-play)는 기획서의 범위 검토용이다. [S7](https://basmith.net/cna/)은 잠정 재서술이며 사이트 자체에 규칙 CC BY-SA 4.0, 데이터 CC0, 코드 MIT를 표시한다. 이 표기를 SPI 원본이나 개별 자산에 확대 적용하지 않는다.
- [S11 공개 개요](https://tangled.org/glassparency.bsky.social/cna-agent-sim)에서 확인한 [커밋](https://tangled.org/glassparency.bsky.social/cna-agent-sim/commit/bf69631125792b8944afac67e6a1ce66897ac37e)은 `bf69631125792b8944afac67e6a1ce66897ac37e`이다. 공개 설명상 단축 시나리오의 18개 작전 단계 중 4개를 기록한 상태다. 전체 캠페인 검증 근거로 사용할 수 없다. 개요에서 라이선스 근거를 찾지 못했고 패키지 메타데이터 링크도 열리지 않았다. 코드 재사용 및 재현 시험은 보류한다.
- 이번 조사는 공개 색인과 서지 정보, 프로젝트 설명을 열람했다. 원본 파일·표·그림·외부 소스 코드를 저장하거나 배포하지 않았다. 제공 자료는 로컬 검토, 변환, 재배포의 허용 범위를 각각 확인한다. 공개 승인이 없으므로 외부 배포는 차단한다.

## 실행 환경과 한계

| 검사 | 직접 확인한 내용 | 남은 제약 |
|---|---|---|
| 도구 | Windows x64, PowerShell 7.7.0, Codex 앱 패키지 26.1209.5187.0, CLI 0.166.0, Git 2.54.0 | 현재 폴더는 Git 저장소가 아니다. 커밋과 worktree 없음 |
| 개발 환경 | Python 3.14.0, SQLite 3.50.4, Node 25.9.0 | 격리 모드 Python의 openai·openai_codex·pytest·hypothesis, 현 위치 Node의 @openai/codex-sdk는 미검출 |
| 자원 | 논리 CPU 16개, .NET GC 가용량 약 63.7 GiB, C 드라이브 여유 약 200.3 GiB | 관측값이다. 독점 가능 용량이나 승인된 실행 한도는 미정 |
| Astra | `list_agent_models`에서 Astra 3종 확인. `gpt-6.3-astra`를 명시한 독립 컨텍스트 2개 생성 성공. 추론 강도 기본값 사용 | 요청 수락까지만 확인. 서버 측 빌드 및 턴별 실제 요금 미확인 |
| 동시성 | 세션 표시 4슬롯에 루트 포함. `list_agents`에서 자식 2개와 루트 동시 running 확인. 최초 두 작업의 관측 구간은 약 6.485초 중첩 | 관측 깊이 1. 최대 깊이·지속 가능한 처리량 미측정. 10개 동시 좌석 미검증 |
| 구조화·지속성 | JSON 형식 응답 3건. 완료된 작업자에게 기존 확인값과 파일 수를 다시 묻자 일치. 로컬 15초 대기 프로세스는 제어 반환 후 정상 종료 | 강제 스키마, 앱 재시작 복원, 장시간 runner, 타임아웃 및 장애 복구 미검증 |
| 격리 | 서로 다른 작업자가 읽은 공유 문서 해시를 루트가 재계산해 확인 | 읽기 전용 요청으로 파일 열람을 차단할 수 없다. 쓰기·비밀·시드 접근 시험은 수행하지 않았다 |
| 사용량 | 계정 조회 시점에 10,080분 구간의 계정 전체 사용량 30% 표시 | 프로젝트별 토큰·모델 요청 수·비용 귀속 및 강제 상한 미확인. 이 비율을 작업 예산으로 사용할 수 없다 |

[서브에이전트 문서](https://developers.openai.com/codex/subagents)와 [설정 참조](https://developers.openai.com/codex/config-reference)는 기능 확인용이다. `agents.max_threads`는 현재 문서상 별칭이다. 설정 변경은 없었다. [비대화형 모드 문서](https://developers.openai.com/codex/noninteractive)와 CLI 도움말에서 `exec --json`, `--output-schema`, `resume`을 확인했다. 문서의 `turn.completed.usage`는 향후 계측 후보이다. 별도 모델 세션이나 [SDK](https://developers.openai.com/codex/sdk) 호출은 시험하지 않았다.

## 다음 결정

1. **P0 보완** - 제공 자료의 사용 범위, 판본, 해시, case·표별 누락 및 우선 검토 대상을 확정한다. 원본을 확인할 수 없는 분기는 차단한다.
2. **P1 승인안** - 현재 설치된 Python 3.14 표준 라이브러리와 unittest, 로컬 CLI, JSONL을 우선 제안한다. 별도 개발 경로를 정하고, 출처가 확인된 범위 및 검증용 소형 자료에 한정한다. 변경 후보는 `schemas/`, `rules/`, `src/cna_core/`, `src/cna_data/`, `tests/`이다. 새 설치·공개·승인 없는 다음 단계 작업은 제외한다.
3. **초기 작업 한도 제안** - 승인 후 소규모 로컬 검증 1회에 30분, 작업자 최대 2명, 프로세스 2개, 메모리 2 GiB, 새 파일 100 MiB, 경기·검색 노드·재시도·외부 API·추가 결제 각 0. 모델 호출·토큰 상한과 측정 방법은 미합의다. 시간·비용을 검증할 수 없는 대량 작업은 열지 않는다.
4. **경쟁 부문 별도 조건** - 좌석마다 관측과 허용 명령만 전달하는 독립 실행 경계를 마련한다. 가상 비공개 자료로 파일·상대 정보·시드 접근 거부를 검증하고 사용량·실패·재개 증거를 확보해야 한다. 이 조건은 정식 좌석 실험에 적용한다.

[작업 기록](../build-log.md) · [독립 검토 및 재검사](../reviews/P0-QA-001.md)
