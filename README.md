# CNA-AI

*The Campaign for North Africa*의 전체 캠페인을 디지털로 재현하고, 2~10인 AI의 역할 분담과 조기 종료 경로, 실행 시간을 연구합니다.

**현재 P2 육상 규칙을 개발하고 있습니다.** [P1 표본 심사](archive/p1/p1-r13/README.md)와 [P2-BG 심사](land/GATE.md)에서 통과한 범위는 개발용 표본입니다. 정식 캠페인과 경쟁 기록은 보류 중입니다.

## 연구와 검증

| 목적 | 시작점 |
|---|---|
| 연구 질문별 결과와 한계 확인 | [연구 색인](docs/README.md) · [논문용 근거표](docs/research/evidence.csv) |
| 단계별 판정과 시험 확인 | [검증 자료](harness/README.md) · [육상 개발 이력](harness/land-history.md) |
| 설계와 다음 단계 확인 | [연구 목표](GOALS.md) · [로드맵](PLANS.md) · [문서 작성 지침](docs/STYLE.md) |
| 이전 구현과 자료 범위 확인 | [P1·P2 보관소](archive/README.md) · [자료 안내](reference_pack/README.md) |

## 공개 검증

저장소 루트에서 Python 3.14 표준 라이브러리로 실행합니다.

```sh
python -I -B -X utf8 tools/research_docs.py
python -I -B -X utf8 archive/p1/p1-synthetic/src/cna_core/cli.py test
python -I -B -X utf8 archive/p1/p1-synthetic/src/cna_core/cli.py verify p1-ad-001 --anchor fbd4bc2e462d264b1e98369575642ae3c25fdc71730013ffba44f6bb548ecd66
python -I -B -X utf8 harness/land_check.py
```

[재현 절차](land/VERIFICATION.md)에서 공개 시험과 비공개 원본 대조를 구분합니다. 원본 PDF와 전사 자료는 공개 저장소에서 제외합니다.
