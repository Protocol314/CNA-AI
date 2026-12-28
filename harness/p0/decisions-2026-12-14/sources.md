# P0-D1 · 판정 근거와 검수 기준

> 단계 기록 · [연구 색인](../../../docs/README.md) · [검증 자료](../../../harness/README.md) · [현재 재현 절차](../../../land/VERIFICATION.md)
>
> 상태와 실행 예시는 작성 당시 기준이다.

2026-12-14 KST. 원본 판독과 공개 자료 추가 조사를 구분했다. 프로젝트의 판정 책임자는 root다. 등록부 (비공개)의 각 근거는 아래 ID와 PDF 면을 함께 사용한다. 이전 보류 기록 (비공개)은 변경하지 않는다.

## 원본

자료 ID와 SHA-256은 [로컬 원본 잠금 목록](../final-2026-12-14/source-lock.json)에 고정했다. [입수 기록](../2026-12-14/core-files.csv)에 발행 코드와 함께 볼 URL·입수 시각이 있다. 파일별 판본은 [검토표](../final-2026-12-14/document-review.csv)에서 확인한다. PDF는 1부터 센다. 웹 링크는 확인 경로이며 로컬 해시의 진위를 보장하지 않는다.

| ID | 판독 지점과 효력 |
|---|---|
| SPI | [SPI 1979년 9월 정오표](https://www.spigames.net/db_pages/ERR_CampaignforNorthAfrica.pdf) 1면 지도·§4·8, 2면 §15·19·29, 3면 §41·59·60, 4면 보완 편제. 1면의 자체 판단 권고에 따라 모순을 기록한다. 프로젝트 판단의 공식 지위는 부여하지 않는다. |
| LAND | [Land 9~10면](https://www.spigames.net/PDFv10/CNA_LandGameRules.pdf#page=9) §4.42·4.5, [29면](https://www.spigames.net/PDFv10/CNA_LandGameRules.pdf#page=29) §19.2, 31면 §20.47, 41면 §29.1. 45~46면 부록은 별지와 분리한다. |
| MAP | [지도 C](https://spigames.net/PDFv10/CNA_Maps.pdf#page=3) §37.42의 각주가 인접 시트의 동일 좌표 간격을 직접 제시한다. 지명 행과 [합본 26면](https://www.spigames.net/PDFv10/CNA_AirGameRules.pdf#page=26), [추축 전용표 12면](https://spigames.net/PDFv10/CNA_ChartsAxisPlayer.pdf#page=12)을 독립 대조했다. |
| FULL | [합본 29~32면](https://www.spigames.net/PDFv10/CNA_AirGameRules.pdf#page=29) §59·60, [41~42면](https://www.spigames.net/PDFv10/CNA_AirGameRules.pdf#page=41) §64.2~76. [영연방 전용표 10면](https://spigames.net/PDFv10/CNA_ChartsCWPlayer.pdf#page=10)에는 일반 소속 제한이 있다. 분리본은 동일 스캔이다. |

## 공개 대조 자료

[공개 보관 목록](https://www.spigames.net/campaign_for_north_africa.htm) 및 [정오표 목록](https://www.spigames.net/errata_menu.htm)을 확인했다. 이번 검색에서 1979년 9월 별지의 모순을 다시 정정하는 후속 공식 문서는 확인하지 못했다. [CNA Living Rules](https://basmith.net/cna/)는 SPI와 독립된 잠정 재서술이다. 아래의 W 항목들은 같은 프로젝트의 자료이며 여러 독립 투표로 세지 않는다. [판정 목록](https://basmith.net/cna/rulings/register)의 채택 상태는 해당 사이트에만 적용된다.

| ID | 확인 내용과 위치 |
|---|---|
| W1 | [Special rules · Weather](https://basmith.net/cna/rules/90-special) 및 [Changes · E-024/025](https://basmith.net/cna/rules/changes). §29.1에 맞춘 계절 경계와 첫 턴을 지지한다. |
| W2 | [Data conventions · Map geometry](https://basmith.net/cna/data/). 33열에서 다음 시트 01열로 이어지는 인접 관계와 Malta 분리를 지지한다. 모든 해안 칸의 지형을 보증하지 않는다. |
| W3 | [Organisation · R-100 적용 본문](https://basmith.net/cna/rules/70-organisation). 직접 명명된 증원은 일정 우선, 별도 후발·제외는 구분한다. R-100 단독 페이지 접근에 실패해 해당 본문을 확인했다. |
| W4 | [R-096](https://basmith.net/cna/rulings/R-096). 초기 배치와 첫 도착의 중복 억제 근거다. 철수 후 복귀까지 지우지 않는다. |
| W5 | [Group One · R-094/095/097](https://basmith.net/cna/rules/scenarios/10-the-italians). 초기 중복과 첫 문단의 효력, 개시 전 일정 해석을 검토했다. |
| W6 | [Group Five · Victory](https://basmith.net/cna/rules/scenarios/50-campaign-game)와 [R-109](https://basmith.net/cna/rulings/R-109). 원본의 양수 구간과 공백을 구분했다. 0점·음수의 처리는 커뮤니티 해석이다. |
| W7 | [Combat · §15.55](https://basmith.net/cna/rules/60-combat)와 [정오표 2면](https://www.spigames.net/db_pages/ERR_CampaignforNorthAfrica.pdf#page=2). 공개 재서술이 본문의 배속 조건을 보존한다. 명확한 공식 후속 해명은 확인하지 못했다. |
| X1 | [별도 프로젝트의 지도 조사](https://tangled.org/glassparency.bsky.social/cna-agent-sim/blob/wip%2F2026-11-01/docs/rules/source-notes/map-geometry.md)는 검색 발췌만 확인했다. 해안 경계 재검토 위치를 찾는 용도로만 사용했다. 중첩을 증명하는 근거는 로컬 지도와 §37.42다. |

공개 검색에 내부 파일·이미지를 보내지 않았다. 외부 구현과 수치 데이터는 가져오지 않았다. 공개 페이지의 내용은 바뀔 수 있다. 웹 자료의 판독일과 판단 요지를 기록했으며 제3자 판본 또는 코드를 고정한 적은 없다.

## 먼저 정한 검사 기준

- 이전 검사의 14개 대조군과 10개 PDF 해시를 다시 확인한다. 검사가 끝난 이전 산출물에 덮어쓰지 않는다.
- 결정마다 원본 ID·해시·면, 선택하지 않은 해석, 범위, 예외 및 경계 예제를 연결한다. 공개 근거의 ID가 있어야 해당 자료를 인용할 수 있다. 원본과 다른 재정은 FULL-ADJUDICATED 전용이다.
- 기존 정정 152개 ID와 범위 21개 ID가 정확히 한 번씩 대응해야 한다. 확인 위치만 있는 행은 판독 완료로 올리지 않는다. 테스트 설계와 실행 결과를 구별한다.
- 예산 확대, 정식 승인 승격, 미결 해제, 빈 근거, 중복 및 누락을 거부한다. 선택된 규약의 경계값은 별도 산술 대조를 수행한다. P1 코드, 전체 게임 및 외부 배포는 검증 대상에서 제외한다.
