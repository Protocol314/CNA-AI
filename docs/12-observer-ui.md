# S12 · 관전 웹 UI 및 연구 콘솔 기획

| 유형 | 관련 단계 | 연구 질문 |
|---|---|---|
| 설계 명세 | P9 | [RQ2](research/RQ2.md) · [RQ5](research/RQ5.md) |

## 연구 질문

관전자에게 어느 시점의 어떤 정보를 공개하는가?

## 자료와 방법

재생 기록과 관측 권한을 기준으로 표시 항목을 정의한다.

### 디자인 방향

연구용 통제 패널. 장식적인 전투 애니메이션보다 지도·부대·상태·시계·검증 증거의 정확성 우선. 모노크롬 다크 기본, 진영과 상태를 제한된 색 및 아이콘/문자 형태로 표시한다. UI는 기존 원본 아트를 무단 복제하지 않고 권리 확인한 자체 지도 표현을 사용한다. FE에서 임의 규칙 계산/승패 판정 금지.

### 화면 구성

```text
┌ CNA-AI | run ID | FULL-STRICT | N=6 | GT 24 / OS 2 | LIVE / REPLAY ┐
│ Actual elapsed / IGT / model calls / status / validation               │
├─────────────┬─────────────────────────────┬───────────────────────────┤
│ Seat roster │ Hex map + unit layers       │ Selected unit / phase      │
│ Axis / CW   │ terrain / supply / air      │ resources / rule refs      │
│ roles       │ pan / zoom / filters        │ command & public rationale │
├─────────────┴─────────────────────────────┴───────────────────────────┤
│ Event timeline | phase navigation | play / pause | 1x / 10x / max    │
│ Read-only verification: previous hash → current hash → terminal       │
└───────────────────────────────────────────────────────────────────────┘
```

### 주요 페이지

| 페이지 | 실제 표시/기능 |
|---|---|
| Experiments | 9개 N, 25개 배치 heatmap, 2,704 분할 필터, plan/active/done/DNF/invalid |
| Live match | 현재 game clock, 제한 정보의 지도, 좌석 역할, phase graph, 최근 합법 이벤트 |
| Replay | GT/OS/phase 이동, 재생/일시정지, snapshot seek, event diff, 공개 관측 전환 |
| Search explorer | 탐색 분기·깊이·가치·pruned 여부, 증명 등급, best known candidate |
| Leaderboard | 부문별 IGT/RTA, 진영, N, 예산, 모델, 상대, seed 분류, verification |
| Rule audit | SPI case, 상태, 출처, 테스트, ADR, strict blocker |
| Resource monitor | queue, active/cumulative agent tasks, 호출/토큰/시간, disk, failure reason |

시각화 필터는 원본 관측 제한을 준수한다. 경기 중 spectator 공개 정보만 제공하고 연구 관리자 전지 뷰는 별도 권한을 사용한다. 경기 후 공개 상태와 hidden 상태를 명시적으로 구별한다. 맵은 2D hex tile/Canvas를 권장하며 화면 밖 렌더링 생략, Web Worker의 읽기 전용 parsing, 큰 로그의 단계별 pagination을 적용한다. 3D는 필수가 아니며 정확도나 처리속도를 낮추면 제외한다.

### 시간 제어

Play/Pause, step event/phase/OS/GT, seek, playback 1x/10x/100x/Max. Live 경기 일시정지 버튼은 운영자에게만 실제 pause 요청을 보낼 수 있으며 정식 continuous RTA 분류에 영향을 주고 로그에 기록한다. Replay 표시 배율과 엔진 processing speed는 분리한다. 공식 경기의 state 직접 수정, seed 변경, 턴 건너뛰기 UI는 제공하지 않는다. 검색 branch 생성은 읽기 전용 snapshot을 fork해 별도 run으로 생성한다.

### UI 인수 조건

- 입력 없는 dummy button/가짜 기록 금지. 빈 상태와 오류 상태는 명시적으로 표시한다.
- 임의 시점 seek 후 표시 상태 hash와 원본 replay hash 일치.
- 2~10 좌석 및 긴 role label, 좁은 화면에서 필터/표 접근 가능.
- 매치 종료 전 상대 비공개 상태 조회 실패 및 network payload 검사 통과.
- 관전 UI가 중단되어도 engine/match 진행에 영향 없음. 큰 로그에서 virtualization 성능 실측.

## 결과

이 문서는 검토 기준을 정의한다. 관측 결과와 미실행 항목은 [RQ2](research/RQ2.md) · [RQ5](research/RQ5.md)에 구분해 기록한다.

## 한계

화면 설계는 실제 관전 세션의 성능 측정에서 제외한다.

## 재현과 근거

[연구 색인](README.md) · [검증 자료](../harness/README.md) · [문서 작성 지침](STYLE.md)
