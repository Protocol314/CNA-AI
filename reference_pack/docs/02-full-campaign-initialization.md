# Full Campaign 초기 편제 확보 명세

## 연결 관계

- Full Campaign은 §64.2–64.4에서 시작/종료 및 초기 배치 참조를 확인한다. 비공식 Living Rules의 [Group Five](https://basmith.net/cna/rules/scenarios/50-campaign-game)는 GT1/OS1부터 GT111/OS3까지, 시작 상태는 Group One으로 설명한다.
- [Group One](https://basmith.net/cna/rules/scenarios/10-the-italians)과 원본 §60.3–60.7을 대조해 양 진영의 지상군·항공·차량·보급·항만·시설 및 주도권을 구축한다. §59 초기화 공통 규칙 및 §64의 예외가 우선한다.
- 원본 진영별 차트의 OA(Organization/Arrival) 및 Reinforcement Schedules, 장비 특성표를 시나리오 배치와 결합한다. 현재 직접 차트 전문을 보지 못했으므로 실제 표 이름·페이지 범위는 획득 후 확정한다.

## 데이터 추출 대상

| 데이터 | 필수 필드 |
|---|---|
| 유닛 마스터 | unique ID, 원본 약칭, 국가, 진영, 종류, 부모/부속 가능 관계, counter ID, TOE 기준 및 단위 |
| 초기 배치 | GT/OS, 유닛 ID, 원본 hex/선택 가능 배치 구역/off-map, 실제 TOE, 초기 편제/부착, 응집력·상태, 수송/보급 |
| 지상 장비 | 유형, 원본 code, 해당 특성표, 점수/단위/전투 관련 값 |
| 공군 | 기종, 수량/개별 식별 규약, 편대·조종사·비행장·SGSU, 정비 상태 및 임무 관련 제약 |
| 군수 | 공급 거점 ID, 종류/수량/단위, 적재와 차량 유형, 항만/시설/재고/수송 배정 |
| 증원·철수 | GT/OS, 이벤트 유형, 유닛·장비·TOE, 조건, 목적지 후보, 출처 |
| 승리 | 검사 시점, 점유 및 보급 조건, 자동 종료와 정상 종료, 예외 적용 |

선택형 초기 배치(플레이어가 규칙에 따라 위치/구성을 선택)는 고정 좌표로 강제하지 않는다. 초기 배치 결정을 별도 legal action으로 처리하고 기록한다. 미확정 값은 null+blocked로 두며 0으로 대체하지 않는다. 실제 역사 OOB는 게임에 반영되지 않은 경우 원본 게임 데이터의 대체물이 아니다.

## 초기 OOB 교차검증 후보

Friend or Foe의 [영연방 초기 장부](https://docs.google.com/spreadsheets/d/1c7FoyY8qjqFw_oa3iaT94BZl2XFhjegHxGLh7t1Xj2s/edit?usp=sharing), [추축군 초기 장부](https://docs.google.com/spreadsheets/d/12u5HLB_FNOj2mykVmyTIqWnUmQN4hwBWktG3_PwXFYI/edit?usp=sharing)는 사이트에 게시된 직접 링크이다. 이번 조사에서 내용 접근에 실패했으므로 자료를 확보한 것으로 간주하지 않는다. 로그인 또는 권한이 필요하면 정식 접근 요청만 사용한다.

Living Rules가 설명하는 데이터 경로 `data/scenarios/campaign-game.json`, `data/scenarios/grazianis-offensive.json`, `data/oa/`는 참고용 경로명이며 다운로드 URL이 확인된 것은 아니다. 원본 대비 추출 값과 커뮤니티 추가 판정을 비교하는 데 사용한다. 전체 초기 편제가 확보될 때까지 canonical initial state는 생성하지 않는다.

## 검증 조건

모든 시작 유닛의 OA·장비·배치 근거 연결, 중복 토큰/중복 부착 방지, 부모-자식 관계 순환 검출, 정오표 반영, 각 수량 및 단위 검증, 선택 배치 조건 검증, 시나리오 별 예외 및 모듈 프로필 반영, 원본 표의 총계 및 부분합 일치 여부 확인. 초기 상태 fixture에는 원본 hash와 adjudication hash를 기록한다.
