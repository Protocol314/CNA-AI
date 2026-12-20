# CNA-AI

*The Campaign for North Africa*의 전체 캠페인을 디지털로 재현하고, 2~10인 AI 자율 플레이와 경로 탐색, 스피드런을 연구하는 프로젝트입니다.

**[P2 육상 규칙을 개발하고 있습니다.](harness/land-history.md)** [P2-AC 수리 검증](harness/p2/ac-2026-12-17/result.json)에서 이어지는 단계별 구현과 시험 결과를 기록합니다. 정식 캠페인 실행은 보류 중입니다.

## 합성 코어 검증

저장소 루트에서 Python 3.14 표준 라이브러리만으로 실행합니다.

```sh
python -I -B -X utf8 p1-synthetic/src/cna_core/cli.py test
python -I -B -X utf8 p1-synthetic/src/cna_core/cli.py verify p1-ad-001 --anchor fbd4bc2e462d264b1e98369575642ae3c25fdc71730013ffba44f6bb548ecd66
python -I -B -X utf8 harness/land_check.py
```

공개본에서 P1 합성 시험 45건, [P2-AC까지의 육상 모듈 시험 170건](harness/build-log.md#public-tests)과 [AD 이후의 누적 시험](harness/land-results/)을 실행할 수 있습니다. 원본 PDF, 전사 데이터와 판독값이 포함된 코드·검증 기록은 비공개입니다. 원본 대조와 P2 통합 실행에는 비공개 자료가 필요합니다.

[설계](docs/01-project-design.md) · [로드맵](PLANS.md) · [작업 이력](harness/build-log.md) · [P1-R13 게이트 심사](p1-r13/README.md)
