# Codex 운영 체크리스트

[연구 색인](../docs/README.md) · [작성 지침](../docs/STYLE.md) · [검증 자료](README.md)

## 시작 전

- [ ] 승인된 phase/experiment ID와 예산, 책임자, 변경 범위가 존재한다.
- [ ] 설치된 Codex 버전/모델/agent 기능 및 실제 권한·한도를 확인했다.
- [ ] 원본 규칙/표/데이터 출처와 권리 manifest 및 adjudication을 고정했다.
- [ ] FULL-STRICT 규칙 적용 범위 검증 및 필요한 gate가 통과했다.
- [ ] 2~10 논리 좌석 ID, 역할 분할, 정책 및 정보 격리를 확인했다.
- [ ] 정책, ruleset, commit, data hashes, seed commitment 및 실험 집합을 동결했다.
- [ ] 테스트/탐색/평가 seed 분리, DNF/fallback/timeout 정책, 정식 기록 부문을 고정했다.
- [ ] 디스크·CPU·RAM·동시 실행 수·호출/토큰/벽시계 한도를 설정했다.
- [ ] 대량 실행 승인과 실제 작은 파일럿이 완료되었다.

## 실행 중

- [ ] 한 run에 한 writer만 commit한다. worker lease/heartbeat와 fencing을 추적한다.
- [ ] 비공개 데이터와 RNG 접근을 제한하며 상대 좌석 간 정보 혼합을 차단한다.
- [ ] 엔진이 합법성/승패를 판정한다. 모델이 자체 승리 선언/결과 덮어쓰기 하지 않는다.
- [ ] 정식 로그에 재시도, 실패, fallback 및 모든 측정값을 남긴다.
- [ ] 실제 물리 worker 수/누적 위임 작업 수/논리 좌석 수를 분리해 집계한다.
- [ ] 승인 상한 도달 시 새 호출을 중지하고 체크포인트를 만든다.
- [ ] 규칙·정책·모델 변경 발견 시 새 experiment/version을 생성한다.

## 장애 대응

| 상황 | 행동 |
|---|---|
| rate/quota 제한 | backoff 또는 일시중단, 제한을 우회하지 않음 |
| AI malformed/timeout | 제한 재시도, 실패/fallback 표시, 임의 pass 금지 |
| stale/duplicate command | validate/reject 또는 동일 결과 재반환, RNG 소비 금지 |
| crash/lease expiry | 마지막 commit 복원, 새 fencing token, 중복 commit 차단 |
| disk full/메모리 부족 | 새 작업 중단, 가능한 안전 checkpoint, DNF 또는 resume 분류 |
| 원본 해석 오류 | 해당 strict run quarantine, 규칙 ADR 및 수정 버전 검증 |
| 정보 유출 | 해당 경쟁 결과 무효, access log 조사 및 격리 보강 |
| replay mismatch | 기록 무효화, 최초 불일치 저장, 원본 로그 변경 금지 |

## 종료 후

- [ ] 등록/완료/실패/미실행 수의 합계가 맞는다.
- [ ] terminal 결과 및 phase/RNG replay 검증이 완료되었다.
- [ ] 스피드런 부문·IGT/RTA/전처리·비용/상대 조건이 구분되어 있다.
- [ ] 25개 배치/2,704 분할 커버리지와 플레이 경로 탐색 한계를 보고했다.
- [ ] 원본 자료·모델·서브에이전트 한도·비용·재현성의 미확인 항목이 기록되었다.
- [ ] 외부 공개/비용 추가 지출은 별도 승인 상태이며 자료의 권리를 확인했다.

## 연구 기록 마감

- [ ] 연구 질문, 단계, 결과 ID와 인용 항목을 연결했다.
- [ ] 관측값과 가정, 공개 시험과 비공개 대조, 실패와 미실행을 구분했다.
- [ ] `python -I -B -X utf8 tools/research_docs.py`와 변경 범위의 검증을 수행했다.
