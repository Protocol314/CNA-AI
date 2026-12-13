# 지도 및 참조표 데이터화

## 지도

SPI 아카이브는 5개 지도, 1 hex 약 8km, 1,800개 카운터를 설명한다([자료 페이지](https://spigames.net/campaign_for_north_africa.htm)). 원본 `maps` 파일 및 스캔의 전체 판독 여부는 미확인이다. 지리정보를 현대 지도의 좌표로 추정해 게임 지도에 넣지 않는다. Malta 등 off-map 및 별도 영역은 원본 규칙의 표현을 확인한다.

지도 추출 시 `sheet_id`, `printed_hex_id`, terrain, hexside type, 도로/철도/트랙, 도시/항구/우물/오아시스, 시설, 연결 및 비게임 공간, 각주와 출처를 기록한다. Hex 주소는 원본 인쇄 문자열을 유지하고 내부 axial ID와 일대일 매핑을 별도 검증한다. 앞/뒷면 스캔, 지도 이음매, 격자 방향, 축척, 누락된 경계, 불연속 도로, 중복·미연결 노드를 검사한다. Map D의 공식 정오표는 `docs/04-errata-review.md` 참조. 아트는 공개 저장소에 올리지 않으며 직접 제작한 기하학적 hex 렌더러와 사실 기반 데이터의 이용 권리도 별도 검토한다.

## 차트

`charts-shared` 16 PDF 페이지는 메타데이터로 확인됐다. `charts-axis`, `charts-cw`, `log-sheets` 등은 링크 후보이며 페이지 내용 미확인이다. 실제 파일의 인덱스와 원본 case 참조로 표 목록을 작성한다. 표의 머리글/행/열/확률 범위, 각주, 단위, 경계 조건, rounding, modifier 및 예외를 전사한다. 일반적인 후보: 이동/지형/행동 능력, 전투 결과, 차량 고장·정비, 날씨, 편제와 장비, 수송·항공·군수. 각 후보에 실제 table ID를 확인해 연결해야 한다.

`templates/table_cells.csv`는 셀 단위 provenance용이다. 한 셀을 독립적으로 2회 전사하고 차이는 사람이 원본과 비교하여 해결한다. 표의 `-`/빈칸/0/불가/미기재는 서로 다르다. OCR 텍스트의 표 행열 정렬은 신뢰하지 않는다. `PDF_METADATA` 상태를 원본 데이터 검증 완료로 승격하지 않는다.

## 카운터와 장부

원본 카운터와 편제표를 대조해 유닛/마커의 종류, 고유성, 표시값과 실제 상태의 차이, 수량 및 앞·뒷면을 정의한다. `log-sheets`에서 기록용 필드·단위를 식별하고, 값 변경 사건과 규칙 case를 연결한다. 원본 그림 대신 독자 아이콘과 데이터 렌더링을 설계한다.

## 구현 산출물 (향후)

`data/map/hexes.json`, `data/map/hexsides.json`, `data/units/oa.json`, `data/tables/*.json`, `data/scenarios/full-campaign.json`, `data/reinforcements/*.json`, `data/provenance.json` 등은 추천 경로일 뿐 현재 만들어진 실데이터가 아니다. 원본/권리 상태 및 이중 검증을 거치기 전 배포하거나 strict fixture에 연결하지 않는다.
