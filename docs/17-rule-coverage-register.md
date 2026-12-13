# 17. 초기 Rule Coverage Register

이 표는 원본 case 추적의 시작점이다. 독립 재서술 사이트의 개요([S7](15-sources-and-risks.md))와 캠페인 항목([S6](15-sources-and-risks.md))을 기준으로 범위를 잡았으며 실제 원본에서 전체 번호/하위 case/제목/표를 검증해야 한다. 아직 IMPLEMENTED/VERIFIED 항목은 없다. 모든 상태는 NOT_COLLECTED 또는 참고 링크 수준이다.

| SPI 범위(후보) | 도메인 | P0/P1 명세 작업 | 검증 요구 |
|---|---|---|---|
| §1–4 | 소개, 구성, 정보 규칙 | 원본 용어·구성, 제한정보, 초기 상태 | 정보 차단, ID 검증 |
| §5–7 | 시간, 능력점수, 주도권 | phase graph, CPA/CP, 반복/반응 | 단계 순서, 시점·경계 |
| §8–31 | Land 세부 | 전체 하위 case 분류, 표·편제·이동·전투·후방/시설 등 | 각 하위 case/상호작용 fixture |
| §32 | 약식 보급/항공 | FULL-STRICT 대체 규칙 차단, 변형에서만 적용 | 모듈 설정 테스트 |
| §33 | Air Game 개요/시퀀스 | 통합 phase graph의 교체/추가 규칙 | Land/Logistics 결합 |
| §34–35 | 기체, 편대·조종사 | OOB 및 상태 모델, 등급/증원 | 수량 및 배치 제약 |
| §36–38 | 시설, 이동/정비 | 비행장·기체 상태, 서비스 | 상태 배타성 |
| §39–46 | 항공 임무/전투 | 모든 임무, 반응, 표와 확률, Malta 관련 규칙 | 원본 표, 단계·확률 |
| §47 | Air Game 약식 군수 | 일부 모듈 profile | strict에서 비적용 확인 |
| §48 | Logistics 개요/시퀀스 후보 | 원본에서 번호/내용 확정 | 결합 절차 검증 |
| §49 | 연료 | 소비·운송·손실, 기간/조건·반올림 | 모든 적용 조건 원본 대조 |
| §50–51 | 탄약, 일반 보급품 | 재고·소비·부족 | 경계와 누적 효과 |
| §52 | 식수, 특수 보급 | 원본 식수/파스타 등 조건 | 정상·부족·회복 시점 |
| §53–54 | 트럭, 창고 등 | 적재·수송·용량·운송 손실 | 보존·예약·공유 자원 |
| §55–57 | 항구, 선단/선박 | 수송 시점, cargo, 항구/기지 | 정산 및 통합 |
| §58 | 약식 항공 | Air 미적용 variant만 | full profile 제외 |
| §59–63 | 시나리오 준비 및 단축 | setup parser, Group One 기준 및 테스트 시나리오 | setup hash, 초기 fixture |
| §64 | Full/Short Campaign | Full GT1/OS1→111/3 및 초기 데이터, 조기/정상 승리 | 종결 경계, 원본 자격·점수 |
| §65 | 디자이너 노트 | 규칙/참고 해설 구분 | 법적 집행 규칙에 잘못 포함 금지 |
| 공식 errata | 수정 규칙·표 | 날짜·판본·원본 참조, 충돌/대체 | 수정 전후 fixture |
| 지도/표/OOB | 데이터 | 원본 전체 자료 인벤토리와 권리 확인 | 셀, 단위, 지도 연결, ID 검증 |

범위 행은 세부 case의 완전 목록이 아니다. P0 완료 시 원본 문서·표에서 case 단위의 machine-readable registry로 분해하고, 해당 profile에서 `applicable`, `not_applicable`, `blocked`를 구분한다. 각 행의 필드는 `rule_id`, `source_hash`, `page`, `case`, `table_ref`, `modules`, `applies_if`, `status`, `adr_id`, `spec_path`, `test_ids`, `reviewer_ids`이다. 소스가 부족하면 해당 부분을 원본에서 확인하기 전 추측으로 구현하지 않는다.
