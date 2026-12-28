# DEV-SLICE v1 사용 안내

> P1-A~D · [검증 색인](../../../../harness/README.md) · [문서 이관 기록](../../synthetic-docs.json) · [당시 문서](https://github.com/Protocol314/CNA-AI/blob/70e661992caf1e3d54be7aadc83ebf963006fcf0/p1-synthetic/schemas/protocol.md)

이 자료는 [ADR-001](ADR-001.md)의 프로토콜 시험용이다. 실제 지도·규칙·승리 조건은 사용하지 않는다. 실행은 프로젝트 루트에서 Python 3.14 표준 라이브러리만 사용한다.

```powershell
python -I -B -X utf8 archive/p1/p1-synthetic/src/cna_core/cli.py audit
python -I -B -X utf8 archive/p1/p1-synthetic/src/cna_core/cli.py test
python -I -B -X utf8 archive/p1/p1-synthetic/src/cna_core/cli.py verify p1-ad-001 --anchor fbd4bc2e462d264b1e98369575642ae3c25fdc71730013ffba44f6bb548ecd66
```

새 합성 기록이 필요하면 아래 명령을 한 번 실행한다. 출력의 `anchor`를 별도 신뢰 경로에 보관한다. 재실행은 새 이름을 쓴다. CLI는 증거 폴더 아래에만 쓰며 기존 디렉터리를 덮어쓰지 않는다.

```powershell
python -I -B -X utf8 archive/p1/p1-synthetic/src/cna_core/cli.py demo sample-02
```

`verify`는 원본 실행 시 돌려준 기준 해시를 요구한다. 결과 코드 0은 통과, 1은 단위 시험 실패, 2는 입력·경로·저장 실패, 5는 기록 검증 실패다. 무결성 오류의 `seq`가 0이면 매니페스트와 전역 조건을 먼저 확인한다. 1 이상이면 해당 명령의 기록과 체크포인트를 확인한다.

## 입력 계약

- [manifest.json](manifest.json)은 프로필과 두 가상 출처의 정규 JSON SHA-256을 담는다. 목록 전체의 신뢰 기준은 [contracts.py](../src/cna_data/contracts.py)의 PIN이다. 자료를 변경하려면 출처와 목록을 재검토하고 새 버전을 만들어야 한다. 시험을 통과시키기 위해 입력에서 해시를 자동 채택하지 않는다.
- [geography.json](geography.json)은 두 구역의 기본 칸 3개와 경계 별칭 1개다. [roster.json](roster.json)은 가상 개체 3개의 시작, 후발, 철수, 복귀를 표현한다. 한 구역에는 여러 개체가 있을 수 있다. 부모 그래프는 참조 완전성과 순환만 검사한다. 같은 시각은 목록 순서를 사용한다.
- JSON 한 문서는 최대 65,536바이트, 깊이 12, 정수 표기 최대 19자다. 중복 키·실수·유효하지 않은 UTF-8을 거부한다. 참조 검증은 기본 칸·별칭·개체 각각 1,024개, 이웃 64개, 이력 4,096개, 시각 0~1,000,000으로 제한한다. 이 한도는 코드의 방어 상한이다. 고정된 두 자료 외의 등록은 허용하지 않는다.

### 명령 한 건

```json
{"run_id":"p1-ad-001","command_id":"a","seat_id":"ALPHA","decision_id":"d0","version":0,"action":"TRANSFER","to":"EAST.GATE"}
```

| 필드 | 조건 |
|---|---|
| run_id, command_id, decision_id | 영문 소문자로 시작하고 소문자·숫자·밑줄·하이픈으로 구성된 1~32자. 결정 ID는 d와 현재 버전의 십진 표기 |
| seat_id, action | 영문 대문자로 시작하는 대문자·숫자·밑줄 1~16자. 호출자와 seat_id 일치 필요. 동작은 TRANSFER만 허용 |
| version | 0~256 정수. bool 제외 |
| to | WEST 또는 EAST와 점 및 대문자 식별자. 별칭을 정규화한 기본 이웃만 허용 |

`Engine.submit(actor, command)`는 신뢰된 로컬 호출자가 따로 제공하는 actor를 사용한다. actor의 칸은 편제에서 결정한다. API 자체는 사용자 인증이나 프로세스 격리 수단을 제공하지 않는다. 기밀 정보와 개인정보를 입력하지 않는다.

- 구조 오류는 명령으로 접수하지 않고 ValueError를 반환한다. 형식상 유효한 거부 요청은 사유 코드와 함께 기록한다. 승인된 ID만 중복 방지에 사용한다. 처음 승인된 ID의 재사용은 동작이 달라도 DUPLICATE다. 버전이 지난 요청은 STALE이다.
- 시작 총량은 1, 승인 1회당 이동량은 정확히 1/3이다. 시작 칸은 WEST.HUB이고 표식의 값은 이동량과 무관하다. 입력에는 출발 칸, 잔액, 난수, 결과 필드가 없다. 거부 행은 기록 순번만 증가하며 이벤트는 null이다.
- 난수 규약 `slice-bit/1`은 ASCII 문자열 `slice-bit/1:시드:인덱스`의 SHA-256 첫 바이트 최상위 비트다. 시드는 0 이상 2⁶³ 미만 정수, 인덱스는 0부터다. 시드 17의 첫 다섯 시험값은 0·1·1·1·1이다. 이 규약은 원본의 확률 분포를 검증하지 않는다.

## 저장과 복구

최대 256행, 행당 2,048바이트다. 각 시연은 승인·거부를 합쳐 10행이다. 첫 행의 선행 해시는 헤더 해시, 이후는 직전 행의 정규 JSON 해시다. 상태 해시는 잔액·버전·소비량·승인 ID를 포함한다. 빌드 해시는 프로토콜·엔진·출처 검사·참조 검사 파일의 바이트에 의존한다. 감사 도구와 테스트를 포함한 전체 파일의 해시는 별도 [검사 목록](../evidence/checksums.sha256)에 있다.

저장은 실행 디렉터리를 독점 생성한 뒤 이벤트·체크포인트·매니페스트 순으로 각 파일을 배타 생성하고 flush와 fsync를 호출한다. 중도 실패 시 불완전한 묶음이 남을 수 있다. 유효한 마지막 매니페스트와 신뢰 해시가 없으면 읽기를 거부한다. 체크포인트 복구는 완결된 묶음 안에서 검증된 중간 상태를 재생하는 범위다. 진행 중 프로세스가 강제 종료됐을 때의 실시간 로그 복원은 미구현이다.

[검증기](../src/cna_core/replay.py)는 입력 구조·정규 직렬화·출처 인덱스를 공유하지만 명령 승인, 정수 단위 정산, 난수 비교 및 상태 전이는 독자적으로 수행한다. 순번마다 행 해시와 의미를 먼저 검사하고 그 위치에서 체크포인트 전부를 대조한다. 이어서 저장된 난수와 시드에서 도출한 값을 대조하며 남은 기록을 재생한다. 마지막으로 [엔진](../src/cna_core/engine.py)이 검증된 중간 상태와 승인 ID를 복원해 같은 명령을 다시 처리한다. 이 과정은 기존 실행 폴더를 변경하지 않는다.
