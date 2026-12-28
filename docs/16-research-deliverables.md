# S16 · 최종 연구 산출물 및 공개 기준

| 유형 | 관련 단계 | 연구 질문 |
|---|---|---|
| 설계 명세 | P8~P9 | [RQ1](research/RQ1.md) · [RQ2](research/RQ2.md) · [RQ3](research/RQ3.md) · [RQ4](research/RQ4.md) · [RQ5](research/RQ5.md) |

## 연구 질문

어떤 자료로 연구 주장을 재검증할 수 있는가?

## 자료와 방법

질문별 방법, 표본, 결과, 실패와 한계를 공개 가능한 근거에 연결한다.

### 산출물

| 산출물 | 내용 |
|---|---|
| CNA-Digital | 버전 고정 rulecore, schema/데이터 import, 원본 case 매핑, 합법 명령 API, CLI |
| CNA-AI Runner | seat 정책, 2~10인 topology, 관측 gateway, Codex adapter, 독립 실행 queue |
| CNA-Search | 정확/근사 탐색기, rollout, coverage index, 후보·증명·예산 manifest |
| CNA-Replay | 초기 상태/명령/RNG 기반 재생과 독립 검증, 체크포인트 |
| CNA-Observer | 읽기 전용 관전/실험/기록/규칙 QA 대시보드 |
| CNA-Bench | baseline 및 AI 실험 manifest, 요약 통계, 실패/중단 포함 전체 결과 목록 |
| CNA-Speedrun | 부문별 기록, 검증 보고서, IGT/RTA, 비용 및 상대 조건 |
| CNA Research Report | 연구 질문별 결론, 제한, 재현 방법 및 출처 |

### 공개용 연구 리포트 목차

1. 원본 역사·게임 범위와 규칙 재현 방식. 1,500시간 추정의 한계.
2. 디지털 엔진의 상태 및 원본 규칙 커버리지, 미해결/해석 결정.
3. 2~10인 플레이어 토폴로지와 공정한 계산 예산.
4. 실험 manifest와 데이터·모델/버전·난수·하드웨어.
5. 인원별/진영별 승률, 종료 유형, IGT/RTA, DNF, 비용, 통신량과 불확실성.
6. 2,704 조합의 열거/실제 실행 분포와 미실행 사유. 게임 상태 공간에 대한 커버리지 및 제한.
7. 속도런 및 time attack 기록과 독립 검증. 최소성 증명 등급.
8. 기존 아날로그 1,500시간 추정과 실측 디지털 baseline의 비교, 병목 및 가속 모델.
9. 한계, 재현성, 정보 격리/권리, 후속 과제.

### 최소 데이터셋

`experiment-index`, `topologies`, `run-summary`, `records`, `rule-coverage`, `failure-index`, `resource-usage`, `source-manifest`, `adjudication-ledger`, `replay-verification`. 표에 원본 ID와 해시를 포함한다. 개인 정보/자격증명 및 모델 비공개 정보는 제외한다. 정식 경기마다 terminal outcome이 없는 경우 이유를 명시한다. 미실행 조합도 manifest에 남긴다.

### 결과표 예시(미실행)

| N | topology count | planned | valid | early wins | 111-end | DNF/invalid | median RTA | best known IGT |
|---|---:|---|---|---|---|---|---|---|
| 2 | 1 | TBD | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN | - | - |
| 3~9 | 2,702 | TBD | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN | - | - |
| 10 | 1 | TBD | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN | - | - |

실제 리포트에는 2~10 각각의 행 및 25개 배치별 표를 추가한다. `NOT_RUN`을 0 승리로 해석하지 않는다. 실험 결과가 없는 기획 단계에서는 가상의 승률이나 예상 최고 기록을 제시하지 않는다.

### 공개 검수

제3자가 권리 확인된 데이터 또는 local import 지침과 동일 버전의 엔진으로 공식 기록을 재생할 수 있는지 확인. 코드 라이선스는 권리 검토 후 확정하고 원본 권리는 별도 표시. 외부 공개는 사용자의 명시적 승인 이후 수행한다. 불가능한 원본 데이터 공유로 재현에 제약이 있으면 정확히 표기한다.

## 결과

이 문서는 검토 기준을 정의한다. 관측 결과와 미실행 항목은 [RQ1](research/RQ1.md) · [RQ2](research/RQ2.md) · [RQ3](research/RQ3.md) · [RQ4](research/RQ4.md) · [RQ5](research/RQ5.md)에 구분해 기록한다.

## 한계

예시 표와 실제 집계표를 구별하고 비공개 입력의 제약을 밝힌다.

## 재현과 근거

[연구 색인](README.md) · [검증 자료](../harness/README.md) · [문서 작성 지침](STYLE.md)
