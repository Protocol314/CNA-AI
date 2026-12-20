# CNA-AI

*The Campaign for North Africa*의 전체 캠페인을 디지털로 재현하고, 2~10인 AI 자율 플레이와 경로 탐색, 스피드런을 연구하는 프로젝트입니다.

[P2-AD~AZ 개발 이력](harness/land-history.md)에 수리 차량 복귀부터 단축 시나리오의 배치와 시간표 검증까지 23단계를 기록했습니다. **P2는 부분 구현 상태이며 정식 캠페인 실행은 보류 중입니다.**

## 합성 코어 검증

저장소 루트에서 Python 3.14 표준 라이브러리만으로 실행합니다.

```sh
python -I -B -X utf8 p1-synthetic/src/cna_core/cli.py test
python -I -B -X utf8 p1-synthetic/src/cna_core/cli.py verify p1-ad-001 --anchor fbd4bc2e462d264b1e98369575642ae3c25fdc71730013ffba44f6bb548ecd66
python -I -B -X utf8 harness/land_check.py
```

공개 시험은 P1 합성 코어 45건, [P2-A~AC 170건](harness/build-log.md#public-tests), [P2-AD~AZ 397건](harness/land-results/AZ.json)입니다. 원본 PDF, 전사 데이터와 원본 수치가 담긴 기록은 비공개입니다. [원본 대조와 실행 범위](land/DESIGN.md)는 별도로 관리합니다.

[설계](docs/01-project-design.md) · [로드맵](PLANS.md) · [작업 이력](harness/build-log.md) · [P1-R13 게이트 심사](p1-r13/README.md)
