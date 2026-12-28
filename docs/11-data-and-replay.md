# S11 · 데이터 계약, 저장 및 리플레이

| 유형 | 관련 단계 | 연구 질문 |
|---|---|---|
| 설계 명세 | P1~P9 | [RQ1](research/RQ1.md) · [RQ4](research/RQ4.md) · [RQ5](research/RQ5.md) |

## 연구 질문

중단된 실행을 같은 상태에서 이어 갈 수 있는가?

## 자료와 방법

명령, 사건, 난수, 체크포인트와 최종 해시를 대조한다.

### 스키마 계획

실제 코드는 이후 구현한다. 아래 JSON은 필드 형태와 데이터 책임을 설명하기 위한 예시이다. 실제 source hash, seed, 모델 ID, 규칙 버전은 P0 이후 결정한다.

```json
{
  "schema": "cna.run/1",
  "run_id": "demo-run",
  "experiment_id": "demo-exp",
  "scenario_id": "FULL_CAMPAIGN_GT1",
  "profile_id": "FULL-STRICT",
  "ruleset_hash": "TBD",
  "data_hash": "TBD",
  "engine_commit": "TBD",
  "protocol_id": "limited-info-v1",
  "topology_id": "AXIS:00000/CW:00000",
  "seat_count": 2,
  "policies": {"AXIS-01":"astra-direct-v1", "CW-01":"astra-direct-v1"},
  "model_manifest_ref": "TBD",
  "seed_commitment": "TBD",
  "budget_ref": "TBD",
  "status": "PLANNED"
}
```

토폴로지 ID의 prefix는 AXIS/CW로 통일한다(05번의 RGS 정의). `TBD`가 들어 있는 manifest는 정식 실행하지 않는다.

### 로그 스트림

| stream | 필수 필드 | 가시성 |
|---|---|---|
| commands | seq, command_id, run/seat/decision ID, version, validated status, action | 심사자, 해당 팀 |
| events | event_id, phase, rule_case, payload, before/after state hash, RNG refs | 이벤트별 공개 필터 |
| rng | stream/version, draw index, range/distribution, result, event ref | 경기 중 서버 전용 |
| observations | observation hash, visible field schema, seat/decision, artifact ref | 해당 좌석 전용 |
| communication | message/proposal IDs, sender, recipients, payload, time | 팀 전용 |
| usage | latency, token/call counts, tool calls, retries, resource spans | 운영자, 공개 집계 |
| terminal | reason, winner, victory category, IGT, score, proof refs | 승인 후 공개 |
| verifier | input hashes, first mismatch, result, tool/version | 심사자, 공개 집계 |

canonical serialization (키 정렬, UTF-8, 표준 정수/유리수, 명시된 배열 순서, 스키마 버전)을 사용한다. 각 event는 `previous_event_hash`를 가지고, timestamp 등 결과에 영향 없는 필드는 state hash와 분리한다. 상태 해시와 파일 hash의 역할을 문서화한다. rejected command log는 게임 RNG를 소비하지 않는다.

### RNG 설계

시드 파생 방식과 PRNG 버전을 고정한다. 예: 표준 알고리즘의 버전 명세 및 master seed에서 event domain을 파생하는 방식 중 하나를 선택하여 테스트 벡터를 고정한다. PRNG는 원본 주사위/확률 분포를 보존해야 하며 modulo bias와 경계값을 검사한다. 모델·검색용 RNG와 공식 판정용 RNG를 분리한다. Chance node를 평가하는 도구가 공식 RNG의 미래 결과를 볼 수 없어야 한다.

정식 리플레이는 (A) 기록된 seed·명령으로 재연산, (B) 기록된 draw를 근거로 적용 순서 및 결과 비교를 모두 수행한다. A와 B에서 final state hash가 같아야 한다. 테스트/정식 seed를 별도 저장하고 평가 전에는 hash commitment만 공개한다. seed 노출 위험은 매니페스트 검토 및 파일 접근 시험에 포함한다.

### 체크포인트 및 장애 복구

GT/OS 종료와 일정 사건 수마다 스냅샷을 생성한다. `last_event_seq`, state_hash, ruleset hash, PRNG state, phase/decision window, lease/fencing, pending proposals, policy memory refs, budget usage를 기록한다. 원자적 임시 파일 rename/transaction 및 fsync 정책을 정의한다. 장애 시 마지막 완료 commit까지 복구하고 동일 command_id를 dedup한다. 이미 모델을 호출했으나 결과를 기록하지 못했으면 새로운 호출 사실을 남기고 모델 비결정성 가능성을 명시한다. RTA는 재개 여부와 활성/총 시간을 구분한다.

### 저장 구조

```text
runs/<run_id>/
  manifest.json
  initial.snapshot
  events.jsonl.zst
  commands.jsonl.zst
  rng.jsonl.zst
  observations/    # 제한 접근
  checkpoints/
  terminal.json
  usage.json
  verify.json
  artifact-sha256.txt
```

정식 결과는 원본 파일을 수정하지 않는다. 공개 패키지에는 권리 확인된 데이터/코드·manifest·검증 가능한 명령/이벤트를 포함하며 제한된 원본 데이터는 local import 필요조건 및 hash만 제공한다. API credential, 원문 비공개 정보, 모델 비공개 추론은 저장/배포하지 않는다. 실험 종료 후 seed와 상대 정보 공개 범위는 사전 등록 및 권리와 일치해야 한다.

## 결과

이 문서는 검토 기준을 정의한다. 관측 결과와 미실행 항목은 [RQ1](research/RQ1.md) · [RQ4](research/RQ4.md) · [RQ5](research/RQ5.md)에 구분해 기록한다.

## 한계

해시 일치로 규칙 해석의 타당성까지 보증할 수 없다.

## 재현과 근거

[연구 색인](README.md) · [검증 자료](../harness/README.md) · [문서 작성 지침](STYLE.md)
