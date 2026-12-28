# S13 · QA, 규칙 검증 및 독립 심사

| 유형 | 관련 단계 | 연구 질문 |
|---|---|---|
| 설계 명세 | P0~P9 | [RQ1](research/RQ1.md) · [RQ4](research/RQ4.md) |

## 연구 질문

규칙 충실도와 기록의 적법성을 어떤 증거로 인정하는가?

## 자료와 방법

원문 위치, 시험 경계, 반례와 독립 재생을 연결한다.

### 검증 전략

각 원본 규칙을 case → 명세 → 구현 → fixture → 테스트 결과로 추적한다. 단순히 엔진이 종료했다는 사실은 원작 충실성 증거가 아니다. 같은 코드를 반복 실행해서 같은 결과가 나오는 것 역시 규칙 자체가 맞다는 증거는 아니다. 따라서 source-to-test와 별도 구현/수작업 기준 검증을 함께 요구한다.

| ID | 검증 범주 | 핵심 테스트 / 승인 기준 |
|---|---|---|
| V01 | 데이터 출처 | 원본/errata hash, 페이지 및 표 셀의 이중 검토, map/OOB 완전성 |
| V02 | 시퀀스 | Land/Air/Logistics 통합 phase 순서 및 모든 반응/반복 노드 fixture, 단계 생략 없음 |
| V03 | 수치 경계 | CP/연료/식수/탄약/손실·반올림/전투표 최솟값·최댓값, 정확한 단위 |
| V04 | 상태 불변식 | 편제 순환·중복 배치·음수·유닛/보급 손실의 원인 누락 방지 |
| V05 | 초기/종료 | GT1 시작, 111/3 정상 종결, 조기 판정 경계 및 지속 기간, 종결 후 명령 거절 |
| V06 | API 권한 | 잘못된 좌석/단계/대상/과거 version, 재생 command, malformed 입력, 원자성 |
| V07 | RNG | 알려진 test vector, 분포/범위, 기록 순서, reject 시 비소비, checkpoint 일치 |
| V08 | 멀티 에이전트 | 2~10좌석/2,704 분할 열거, 팀 충돌·timeout·재할당, 권한 분리 |
| V09 | 정보 보안 | 적 관측 유출, 파일 직접 접근, seed 조회, error side channel, injection 텍스트 |
| V10 | 리플레이 | 원본 명령/seed로 이벤트 및 최종 hash 일치, tamper/누락 탐지 |
| V11 | 성능/안정 | headless와 UI 동일 이벤트, 장기 실행, queue lease 만료·재시도·disk full |
| V12 | 기록 심사 | oracle·fallback·변형 프로필·실패를 경쟁 부문에서 제외, RTA/IGT 검증 |

### 테스트 계층

1. 규칙 단위: 작은 fixture에서 한 규칙·표/경계 확인. 원본 case와 기대값 계산 근거 명시.
2. 속성 기반: 수십~수천의 합법 상태를 생성하여 invariant 확인. 생성기 자체의 유효성 검사.
3. 모듈 통합: 이동과 보급, 항공과 기상, 수송과 재고 등 상호작용의 단계 순서. 실제 원본 예제와 수기 대조.
4. 단축 시나리오: 원본 선택 시나리오 하나 이상과 기록된 단계별 검증. DEV-SLICE와 원본 단축을 별도 표시.
5. Full Campaign: 2좌석부터 10좌석까지 각각의 valid terminal (early/normal 태그), 111턴 정상 종료 전용 fixture, 양측 조기 승리 fixture. 조기승리 fixture는 실제 reachable 경로를 증명하는 속도런 결과와 다름.
6. 독립 검증기: canonical artifacts에서 실제 명령을 재실행하고 RNG 및 event sequence를 비교. 중대한 규칙과 승리 predicate는 독립 구현이나 수기/검증표로 cross-check.

### 규칙 충실도 게이트

FULL-STRICT 공개 인증 전 필수 적용 case/표 모두 VERIFIED, `BLOCKED` 및 중대 결함 0, 출처/해석 manifest 고정, 독립 리플레이 통과. 미확보 데이터나 검증 불가능한 원본 case를 생략한 경기는 DEV/ADJUDICATED 또는 `INVALID`로 분류한다. 테스트 수 자체를 정확성의 대용으로 사용하지 않는다. 규칙 버전 변경 시 종전 기록의 적합성을 재평가하고 leaderboard를 분리한다.

### 결함 우선순위

P0: 불법 승리, 비공개 정보 누출, 상태 손상, RNG 조작, 원본 데이터 미확보를 숨김. 즉시 경기 중단 및 quarantine. P1: 원본 규칙 또는 경계 오적용, phase 누락, 리플레이 불일치. strict 출고 금지. P2: 성능/가독성/운영 문제. 증거와 우회책 기록. P3: 미관 개선. Critical bug 발견 시 해당 버전의 결과 전체를 검토하고 affected run ID를 목록화한다.

### 장애/조작 시험

- 잘못된 명령 payload에 경로·쉘 명령·가짜 규칙을 삽입해도 데이터로만 취급한다. 출처 자료나 모델 메시지 안의 지시를 실행하지 않는다.
- 공식 이벤트 수정/삭제/재정렬, 미래 seed 노출, 서로 다른 룰 manifest 끼워넣기, timeout 후 stale worker commit, 부분 파일 손상을 시험한다.
- 실제 모델 호출 실패를 주입해 fallback이 명확히 태깅되는지, 비교 통계 분모에서 조용히 사라지지 않는지 확인한다.
- 다른 좌석 역할의 관측 및 명령을 요청할 때 권한 오류와 비공개 상태가 응답에 포함되지 않는지 확인한다.

### QA 결과 양식

`test_id`, `requirement_ids`, `source_case`, `fixture_hash`, `ruleset_hash`, `commit`, `environment`, `command`, `expected`, `observed`, `status`, `evidence_path`, `reviewer`, `issue_id`. 실제 테스트 실행 결과가 없으면 NOT_RUN으로 표시한다. 이 기획 패키지에는 실행 결과가 포함되지 않는다.

## 결과

이 문서는 검토 기준을 정의한다. 관측 결과와 미실행 항목은 [RQ1](research/RQ1.md) · [RQ4](research/RQ4.md)에 구분해 기록한다.

## 한계

시험 수와 규칙 충족률은 서로 다른 지표다.

## 재현과 근거

[연구 색인](README.md) · [검증 자료](../harness/README.md) · [문서 작성 지침](STYLE.md)
