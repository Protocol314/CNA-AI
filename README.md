# CNA-AI

*The Campaign for North Africa*의 전체 캠페인을 디지털로 재현하고, 2~10인 AI 자율 플레이와 경로 탐색, 스피드런을 연구하는 프로젝트입니다.

[P2-BG 완료 심사](land/GATE.md)에서 개발용 육상 표본은 통과했습니다. **P2는 부분 구현 상태이며 정식 캠페인과 경쟁 기록은 보류 중입니다.** [개발 이력](harness/land-history.md)에서 초기 배치, 승패 판정, 장기 시계와 독립 재생 결과를 확인할 수 있습니다.

## 합성 코어 검증

저장소 루트에서 Python 3.14 표준 라이브러리만으로 실행합니다.

```sh
python -I -B -X utf8 p1-synthetic/src/cna_core/cli.py test
python -I -B -X utf8 p1-synthetic/src/cna_core/cli.py verify p1-ad-001 --anchor fbd4bc2e462d264b1e98369575642ae3c25fdc71730013ffba44f6bb548ecd66
python -I -B -X utf8 harness/land_gate.py
```

공개 시험은 P1 합성 코어 45건, [P2-A~AC 170건](harness/build-log.md#public-tests), [P2-AD~BG 627건](harness/land-results/BG.json)입니다. 원본 PDF, 전사 데이터와 원본 수치가 담긴 기록은 비공개입니다. [검증 범위와 재현 방법](land/VERIFICATION.md)을 별도로 기록했습니다.

[설계](docs/01-project-design.md) · [로드맵](PLANS.md) · [작업 이력](harness/build-log.md) · [P1-R13 게이트 심사](p1-r13/README.md)
