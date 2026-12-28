# S15 · 출처, 검증 한계 및 권리·위험 레지스트리

| 유형 | 관련 단계 | 연구 질문 |
|---|---|---|
| 설계 명세 | P0~P9 | [RQ1](research/RQ1.md) |

## 연구 질문

자료의 신뢰도와 사용 가능 범위를 어떻게 구분하는가?

## 자료와 방법

출처의 용도, 권리 근거와 남은 위험을 대조한다.

확인일: 2026-12-13. 아래는 프로젝트가 참고할 출처이며 전체 원본 규칙을 정밀 대조했다는 의미가 아니다. 원본 자료는 P0에서 확보·판본 및 해시 확인이 필요하다.

### 출처

| ID | 출처 및 URL | 사용 범위 / 검증 상태 |
|---|---|---|
| S1 | SPI, [Land Game Rules (1979)](https://www.spigames.net/PDFv10/CNA_LandGameRules.pdf) | 원본 육상전. 웹 검색에서 표지/도입부 확인, PDF 열기는 되었으나 페이지 이미지 요청 및 전문 추출 실패. 실제 판본 검증 필요 |
| S2 | SPI, [Air Game Rules](https://spigames.net/PDFv10/CNA_AirGameRules.pdf) | 원본 항공전 확보 대상. 이전 조사에서 찾은 링크; 이번에 전문 재검토하지 않음 |
| S3 | SPI, [Scenarios](https://spigames.net/PDFv10/CNA_Scenarios_DupFromAirRules.pdf) | 캠페인 초기 조건·§64 원본 확보 대상. 이전 조사 링크; 이번 전문 미검토 |
| S4 | [SPI Campaign for North Africa 자료 아카이브](https://www.spigames.net/campaign_for_north_africa.htm) | Logistics/공식 정오표/차트/지도 등 탐색 시작점. 이번 직접 열람 오류. 실제 원본 위치·정오표 원문을 P0에서 확인 |
| S5 | [Internet Archive 원본 스캔](https://archive.org/details/campaign-for-north-africa) | 원본 보조 탐색 링크. 이전 조사 기반, 전문·권리 재확인 필요 |
| S6 | [CNA Living Rules: Group Five campaign](https://basmith.net/cna/rules/scenarios/50-campaign-game), [sequence](https://basmith.net/cna/rules/20-sequence-of-play) | 검색 결과에서 GT1/OS1, GT111/OS3, §64.7, 모듈 교체 구조, 작전 단계 확인. 커뮤니티 재서술로 원본 확정 아님 |
| S7 | [CNA Living Rules: overview](https://basmith.net/cna/rules/00-overview), [home](https://basmith.net/cna/) | 자료 분류, 구현 가능하도록 재서술, 정오표·해석 표시. 검색 결과 확인. 사이트 자체가 provisional이라고 설명; 재사용 조건 확인 |
| S8 | [Kotaku, Richard Berg 인터뷰 (2017)](https://kotaku.com/the-notorious-board-game-that-takes-1500-hours-to-compl-1818510912), [Wikipedia](https://en.wikipedia.org/wiki/The_Campaign_for_North_Africa) | 1,500시간이라는 널리 알려진 추정의 역사적 참고. 이전 조사 기반. 실측 baseline으로 사용 금지 |
| S9 | OpenAI, [Codex Subagents](https://developers.openai.com/codex/subagents), [Iterating Development Workflows with Codex](https://developers.openai.com/cookbook/examples/codex/iterating-development-workflows-with-codex) | 공식 운영/AGENTS·계획 문서 구조 확인. 실제 환경의 기능/모델 지원과 구별 |
| S10 | OpenAI, [Codex 공개 설정 소스](https://github.com/openai/codex/blob/main/codex-rs/config/src/config_toml.rs), [Codex as a platform](https://developers.openai.com/blog/codex-as-a-platform?site_locale=en) | 검색 결과에서 agent 설정/exec/SDK 방향 확인. 설치판 설정 스키마와 차이 가능 |
| S11 | [cna-agent-sim (외부 독립 프로젝트)](https://tangled.org/glassparency.bsky.social/cna-agent-sim) | 검색 결과에서 규칙 엔진/AI 정책 기반 유사 선행 프로젝트 확인. 공개 진행 상태는 원문과 커밋을 재검토해야 함. 본 프로젝트와 무관하며 재사용/완성 여부 미검증 |

S6~S7의 사이트와 S11의 프로젝트는 원본 규칙 구현의 기술적 참고 및 선행 연구 확인에 유용하지만 자동 코드/데이터 복제 대상이 아니다. 향후 검토 시 upstream commit, 라이선스, 완성 범위, 재현 가능 fixture, provenance를 별도로 기록한다. 본 패키지에는 원문 대량 인용이나 원본 아트가 없다.

### 주요 리스크

| ID | 리스크 | 영향 | 대응 / 중단 조건 |
|---|---|---|---|
| R01 | 원본 규칙/차트/초기 배치 미확보 | strict 재현 불가 | 원본 데이터부터 확보. 미확보 case는 BLOCKED |
| R02 | 원본 규칙 모호함/정오표 상충 | 결과 차이 | ADR+버전 분리, 독립 리뷰, 미해결 strict 금지 |
| R03 | 라이선스·상표·원본 아트 | 공개/배포 제한 | 권리 확인 전 비공개, 독자 표현, local import. 공식판 오인 방지 |
| R04 | Astra/동시성 계정 한도 | 수백 병렬 실행 불가 | 실제 P0 측정, queue·소규모 실행; 한도 우회 금지 |
| R05 | 조합 폭발 | 모든 경로 탐색 불가 | C1/C2 완전열거, C3 제한 탐색·증명 구별 |
| R06 | AI 토큰 및 벽시계 비용 | full 2,704경기 실행 어려움 | 예산 단계 게이트, 비용/실패 포함 보고, baseline sweep |
| R07 | 비공개 정보/seed 유출 | 공정성 붕괴 | 분리 환경/도구, 관측 테스트, unrestricted 별도 분류 |
| R08 | 게임 규칙 구현 오류 | 허위 승리/기록 | strict 차단, 독립 replay+규칙 교차 검증, 기록 무효화 |
| R09 | 모델 업데이트/비결정성 | 정책 재실행 차이 | 설정과 명령 로그 동결, 모델 재질의와 deterministic replay 구별 |
| R10 | 무한 반복, crash, 파일 동시쓰기 | 경기 중단·로그 손상 | 예산/phase watchdog, checkpoint, lease, single writer |
| R11 | 상대 약화·seed 선별·표본 선택 편향 | 속도런 왜곡 | 블라인드/고정상대/TAS 분리, holdout, 분모 기록 |
| R12 | 기존 유사 프로젝트와 중복 | 개발 낭비 또는 권리 문제 | P0에서 독립 구현과 재사용 타당성 비교, 사용자 승인 |

### 명시적 설계 가정

5직책을 불분할 기능으로 제한, 한 진영 최대 5명, 이름 없는 역할 묶음, 9개 인원 프로필/25배치/2,704조합의 집합, Python 우선, 2D 읽기 전용 UI, 예산 단계별 실험, 모델과 규칙 엔진 분리는 프로젝트가 정한 설계이다. 원본의 모든 가능한 지휘 구조 또는 게임 경로와 동일하지 않다. 실제 권한/비용·완주 시간·기록·규칙 완성도는 현재 미측정이다.

## 결과

이 문서는 검토 기준을 정의한다. 관측 결과와 미실행 항목은 [RQ1](research/RQ1.md)에 구분해 기록한다.

## 한계

참고 문헌의 공개 접근만으로 전사 자료의 배포를 허용하지 않는다.

## 재현과 근거

[연구 색인](README.md) · [검증 자료](../harness/README.md) · [문서 작성 지침](STYLE.md)
