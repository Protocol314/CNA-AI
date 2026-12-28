# S04 · 디지털 규칙 엔진 상세 명세

| 유형 | 관련 단계 | 연구 질문 |
|---|---|---|
| 설계 명세 | P1~P4 | [RQ1](research/RQ1.md) |

## 연구 질문

합법 명령, 거부와 종료를 같은 입력에서 재현할 수 있는가?

## 자료와 방법

단계와 입력을 고정하고 변경 전후 상태와 난수 소비를 비교한다.

### 원칙

CNA의 AI 플레이를 가능하게 만드는 전제는 게임 상태를 정확히 재현하는 엔진이다. LLM이 규칙서를 읽고 임의로 계산하는 방식은 정식 게임으로 인정하지 않는다. 엔진은 결정론적 전이 함수로 구현하되 게임 자체의 확률적 결과는 RNG 스트림으로 모델링한다. 구현 세부 사항은 원본 자료를 확보한 이후 확정한다.

### 상태 구조

| Aggregate | 대표 필드 | 불변 조건 |
|---|---|---|
| Campaign | ruleset_id, scenario_id, phase, gt, os, initiative, terminal | 유효 상태 전이, 종결 후 명령 금지 |
| Map | hex_id, neighbors, terrain, installations, control | 대칭 인접성, 명시적 예외/지도 외 공간 |
| Formation | faction, nation, parent, child_ids, unit_type, hex | 편제 순환 금지, 고유 소유권 |
| LandUnit | TOE components, cohesion, CP, breakdown, posture, attachments | 원본 허용 범위, 이동·분리 시 보존 |
| Supply | location, resource type, quantity, owner, reservation | 음수 금지, 정확한 원본 단위 |
| Transport | truck type, payload, availability, damaged stock, location | 적재 제한·상태 배타성 |
| Airframe | type, squadron, pilot_ref, base, mission, fuel/arming, maintenance | 중복 출격·중복 배치 금지 |
| Personnel | pilot state, prisoners, replacements, withdrawn forces | 원본 조건에 따른 상태 전이 |
| Naval | port, convoy, cargo, ship, expected arrival | 적재·선박 이동/손실 정합성 |
| Visibility | seat/team permissions, revealed/last-known state | 비공개 정보 유출 금지 |
| Victory | occupation history, qualification, points, result | 원본 판정만 인정 |

데이터는 불변 정의와 가변 상태를 분리한다. 이동·보급의 단위가 분수일 수 있으므로 정수 스케일 또는 유리수로 보존한다. 원본이 명시한 반올림 시점에만 반올림한다. 계산 중 float 비교에 의한 경계 오류를 방지한다.

### 단계 그래프

1. Setup: 원본 Group Five Full Campaign 시작 데이터를 검증·로드한다. 진영 및 플레이어의 초기 배치 결정이 규칙상 존재하면 결정 창으로 표현한다.
2. Turn Start: 현재 GT와 규칙 프로필에 해당하는 주도권·해상 수송·정산 관련 단계를 생성한다.
3. OS1~OS3: 원본 통합 절차대로 기상, 조직, 훈련/건설, 육상/항공/수송, 반응, 정비 등 조건부 사건을 실행한다. 아래 순서도는 실제 세부 순서를 정의하지 않는다.
4. Turn End: 통합 규칙에서 지정한 정산 및 종결 검사. GT111/OS3 이후의 추가 절차는 원문에 따른다.
5. Victory: 원본 조기/정상 종료 predicate가 성립하면 terminal 이벤트를 단 한 번 발행한다.

```mermaid
stateDiagram-v2
  [*] --> Setup
  Setup --> TurnStart
  TurnStart --> OS1
  OS1 --> OS2
  OS2 --> OS3
  OS3 --> TurnEnd
  TurnEnd --> TurnStart: 다음 GT
  TurnEnd --> Terminal: 정규 종료
  OS1 --> Terminal: 규칙상 조기 종료
  OS2 --> Terminal: 규칙상 조기 종료
  OS3 --> Terminal: 규칙상 조기 종료
  Terminal --> [*]
```

이는 상위 모델이며 원본에서 허용하는 종료 검사 시점은 phase graph의 실제 노드에만 배치한다. 반응 창, 교대, 반복 구간, 주도권 순서, mandatory housekeeping을 정확히 구현한다. `auto_advance()`는 다음 사용자 결정 창 또는 종결점까지만 수행한다. 게임 내 턴을 건너뛰는 time warp는 금지된다.

### 하위 모듈

| 모듈 | 구현 계약 | 필수 검증 예 |
|---|---|---|
| Phase | 통합 순서, phase ownership, 반응/재진입 | 원본 시퀀스 fixture 대조, 부적법 단계 거절 |
| Land | hex 이동, 지형/수용, 편제, 포격/전투, 차량 손실, 후퇴/예비 | 계산표 경계, 불법 이동, 손실 및 상태 일관성 |
| Logistics | 재고, 소비, 증발/손실, 트럭·창고·항구·수송·보급 경로 | 원본 손실률/시점, 보존식, 예약 충돌, 특수 규칙 |
| Air | 기체/조종사, 출격/귀환, 임무, 전투·정비, 시설 | 중복 투입 방지, 편대/기체 상태 전이, RNG 재생 |
| Reinforcement | 생산·교체·증원/철수 | GT 경계, 선택 규칙, 미사용 점수 일치 |
| Victory | 조기 승리 조건과 종료 시 점수·자격 | GT 경계, 전체 턴 상태 지속, 무승부, 중복 종결 방지 |

규칙 §32/§47/§58 등의 약식 대체 처리와 전체 모듈 처리를 섞지 않는다. 해당 § 번호는 17번 문서의 초기 매핑이며 원본에서 확정한다.

### 합법 행동과 상태 전이 API (개념 명세)

- `observe(seat, decision_id)`: 좌석별 공개 정보만 반환한다.
- `legal_actions(seat, decision_id, page, filter)`: 합법 선택의 표현 공간. 복합 이동 등은 파라미터 도메인·제약을 주고 완성 명령은 validator로 검사한다. 목록을 다 제공하지 못하는 경우 completeness flag를 반환한다.
- `validate(command, state)`: 데이터 변경 없이 권한·시점·규칙·자원 검사. 실패는 안정적 error code와 공개 범위의 사유를 반환한다.
- `apply(command)`: 성공 시 이벤트 batch, 전후 hash, 사용 RNG record, 다음 phase를 원자적으로 확정한다.
- `fork(snapshot, scope)`: 정책 연구용 복제. 실제 공식 run은 변경하지 않으며 seed 접근 정책을 지킨다.
- `victory_check(state, phase)`: 원본 predicate와 근거 case를 기록한다.

명령에는 허용된 한정 enum과 참조 ID만 사용한다. 임의 자연어 명령의 실행, shell 명령, 게임 상태 직접 patch를 금지한다. 엔진의 `auto_advance`와 AI `submit` 구분, 자원 소비·예약·취소·반응 창의 원자성, 중복 command ID 재처리 방지, rejected 명령의 RNG 비소비를 테스트한다.

### 검수에 필요한 산출물

각 module case의 pre/post condition, 원본 표의 데이터/해시, 정상·경계·예외·상호작용 fixture, 원본 사례 재생 결과. 원본을 충분히 확보하지 못하면 개발 단계는 진행할 수 있어도 해당 Full Strict 인증을 부여하지 않는다.

## 결과

이 문서는 검토 기준을 정의한다. 관측 결과와 미실행 항목은 [RQ1](research/RQ1.md)에 구분해 기록한다.

## 한계

검증하지 않은 분기는 정식 실행에서 차단한다.

## 재현과 근거

[연구 색인](README.md) · [검증 자료](../harness/README.md) · [문서 작성 지침](STYLE.md)
