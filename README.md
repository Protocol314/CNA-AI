# CNA-AI

*The Campaign for North Africa*의 전체 캠페인을 디지털로 재현하고, 2~10인 AI 자율 플레이와 경로 탐색, 스피드런을 연구하는 프로젝트입니다.

**현재 단계는 P1-R6입니다.** 합성 데이터로 명령 처리와 리플레이를 검증할 수 있습니다. 원본 대조에서 미해결된 항목 6개가 있어 전체 캠페인 실행은 보류 중입니다.

## 합성 코어 검증

저장소 루트에서 Python 3.14 표준 라이브러리만으로 실행합니다.

```sh
python -I -B -X utf8 p1-synthetic/src/cna_core/cli.py test
python -I -B -X utf8 p1-synthetic/src/cna_core/cli.py verify p1-ad-001 --anchor fbd4bc2e462d264b1e98369575642ae3c25fdc71730013ffba44f6bb548ecd66
```

공개본에는 합성 코어와 원본 검토의 집계 결과를 담았습니다. 원본 PDF, 전사 데이터와 해당 값을 포함한 코드 및 검증 기록은 비공개이므로 원본 검증 절차는 공개본만으로 실행할 수 없습니다.

[설계](docs/01-project-design.md) · [로드맵](PLANS.md) · [작업 이력](harness/build-log.md) · [P1-R6 검증 결과](harness/p1/r6-2026-12-14/result.json)
