# P1-R3 판독 계약 · 2026-12-14 KST

> 판독 계약 · [연구 색인](../../../docs/README.md) · [검증 자료](../../../harness/README.md) · [현재 재현 절차](../../../land/VERIFICATION.md)
>
> 상태와 실행 예시는 작성 당시 기준이다.

승인된 비공개 검토만 한다. AGENTS, GOALS, PLANS, docs/02·13, PROMPTS 관련 항목을 읽고 지정 소스의 SHA-256을 harness/p0/final-2026-12-14/source-lock.json과 대조한다. 기존 로컬 PyMuPDF/PIL 인메모리 렌더만 사용한다. 원본 전체 복제, OCR 외부 전송, 설치, 외부 접속, 재위임, 추가 결제, 게임 실행, 판독 외 파일 변경 금지. 장비 제원·수치, 규칙 문장·표·이미지 전재 금지. 원문을 채팅에 게시하지 않는다. 지시된 과업만 각자의 reference_pack/.local/p1-r3/작업자/ 아래 UTF-8 JSON으로 x 모드 배타 생성한다. 빈칸 추론 금지. 서로의 결과, 구현, 이전 판독·해석 원장 열람 금지.

## E · 정오표 94건

입력 목록은 p1-r3/queue.csv이며 행 순서 고정이다. 1~69 SEP, 70~88 ADD, 89~94 COUNTER. 각 행에서 원본 별지 혹은 부록의 해당 번호와 본문 양쪽을 실제 확인한다. column은 정정문 쪽 열이다. 두 절을 한꺼번에 지목해도 대상으로 나눈 행을 각각 확인한다. 본문에 다른 절이 인접하므로 정확한 절·문단을 확인한다. 본문 여러 면에서 절 번호 검색 시 3단 소형 폭 렌더링 후 해당 열 확대를 권장한다.

결과 errata.json은 {"reader":"A 또는 B","rows":[["link_id","kind","base","fit","note"],...]} 순서의 94행이다. 모든 항목은 문자열이다. 읽지 못했으면 해당 코드에 ?를 쓰고 이유를 적는다. 실제로 보지 못했으면 무조건 ?로 기록한다.

- kind는 별지에 직접 표기한 종류. CORRECTION=correction/important correction, ADDITION=addition/omission, CLARIFICATION=clarification, NOTE=note, OTHER=그 밖의 제목·무표기. Land 부록의 ADD는 모두 ADDENDUM, COUNTER는 COUNTER. 섞인 경우 첫 분류를 사용한다.
- base는 직접 확인한 본문 해당 절 시작 열 1/2/3, 본문 첫 면에 절이 없고 주제나 상위 절만 있으면 PARENT, 자체 신설 조항이면 NEW, 카운터 시트에서 구역·표식을 확인했으면 SHEET. 확인 안 되면 ?. 라벨 확인에 그친 경우 fit은 LOCATOR이다.
- fit은 본문과 정정문 둘을 실제 비교해 선행 차이가 보이면 DIFFERENT, 이미 반영된 동일 문언이면 SAME, 부가 설명·범위 보완이면 EXTEND, 본문만으로 판정할 수 없고 추가 표·다른 절·구성품이 필요하면 RELATED, 소재만 확인하면 LOCATOR, 판독 불가 또는 미검토는 ?. 단일 값의 차이 확인이 가능하다면 DIFFERENT 우선. 물리 시트 단위 비교는 개별 표식 확인과 구분한다.
- note는 4~80자 한국어로 해당 항목에서 실제로 비교한 핵심 하나 또는 보류 이유를 짧게 기록한다. 원문·수치 전재 금지. 공통 문구로 일괄 채우지 않는다. 필드별 검증 후 기록한다. 별지·본문 표기 및 직접 판독 범위 밖의 규칙 판단은 금지한다.
