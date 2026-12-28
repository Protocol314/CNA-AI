# P1 · 합성 코어와 원본 대조

[보관소](../README.md) · [연구 색인](../../docs/README.md) · [단계별 기록](../../harness/build-log.md) · [재현 절차](../../land/VERIFICATION.md)

단계 링크에서 공개 범위의 구현 또는 보고를 확인하고, 결과 링크에서 해당 시점의 검증 자료를 확인한다. 비공개 입력이 필요한 시험은 로컬에서만 실행한다.

| 단계 | 연구 범위 | 증거 |
|---|---|---|
| [P1-A~D](p1-synthetic/) | 합성 입력과 독립 재생 | [검증 자료](p1-synthetic/evidence/README.md) |
| [P1-R1](p1-source/README.md) | 비공개 원본 입력과 시점별 조회 | [결과](../../harness/p1/source-2026-12-14/result.json) |
| [P1-R2](p1-r2/README.md) | 비공개 원본 대조 | [결과](../../harness/p1/r2-2026-12-14/result.json) |
| [P1-R3](p1-r3/README.md) | 비공개 자료 대조 도구 | [결과](../../harness/p1/r3-2026-12-14/result.json) |
| [P1-R4](p1-r4/README.md) | 양측 지상 편제 비공개 적재 | [결과](../../harness/p1/r4-2026-12-14/result.json) |
| [P1-R5](p1-r5/README.md) | 원본 충돌 검토본 | [결과](../../harness/p1/r5-2026-12-14/result.json) |
| [P1-R6](p1-r6/README.md) | 원본 대조와 정오표 처분 | [결과](../../harness/p1/r6-2026-12-14/result.json) |
| [P1-R7](p1-r7/README.md) | 비공개 정오표 적용 | [결과](../../harness/p1/r7-2026-12-14/result.json) |
| [P1-R8](p1-r8/README.md) | 비공개 전사 승인 심사 | [결과](../../harness/p1/r8-2026-12-14/result.json) |
| [P1-R9](p1-r9/README.md) | 비공개 전사 및 1순위 검토 | [결과](../../harness/p1/r9-2026-12-15/result.json) |
| [P1-R10](p1-r10/README.md) | 2순위 64건의 범위 판정 | [결과](../../harness/p1/r10-2026-12-15/result.json) |
| [P1-R11](p1-r11/README.md) | 3순위 판독과 선행 보류 재심 | [결과](../../harness/p1/r11-2026-12-15/result.json) |
| [P1-R12](p1-r12/README.md) | 지도·편제·표식·사건의 비공개 통합 | [결과](../../harness/p1/r12-2026-12-15/result.json) |
| [P1-R13](p1-r13/README.md) | P1 완료 게이트 심사 | [결과](../../harness/p1/r13-2026-12-15/result.json) |

## 합성 코어의 검증 기준

[최초 체크섬](p1-synthetic/evidence/checksums.sha256)은 당시 23개 파일의 기록이다. 경로가 달라진 안내 문서 3건은 [이관 기록](synthetic-docs.json)의 이전 해시와 현재 해시를 함께 검사한다. 실행 코드와 시연 기록은 원래 해시를 유지한다.
