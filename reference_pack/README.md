# CNA-AI Reference Pack v0.1.0

기존 CNA-AI 기획 ZIP(P0 보강)과 별도로 사용하는 원본 자료 확보 패키지. 조사일 2026-12-13.

**중요: 이 ZIP에는 SPI 원본 PDF, 지도 이미지, 카운터 아트 또는 전체 원본 편제표가 포함되어 있지 않다.** 웹에서 PDF 링크 및 일부 페이지/텍스트를 확인했으나 파일 생성 환경에서 외부 DNS 요청과 파일 다운로드가 실패했다. 원본의 재배포 권한도 확인되지 않았다. 따라서 공개 출처 목록, 개별 바로가기, 로컬 확보 및 체크섬 기록 도구, 수집·검증 명세를 제공한다. 링크가 공개적으로 보이는 것과 사용/복제 권한은 별개이다. 접근 권한이 있는 자료만 확보하며 로그인·접근 통제를 우회하지 않는다.

## 구성

- `SOURCE_INDEX.md`: 17개 PDF 경로(핵심 10개, 대체 4개, 역사 참고 3개)와 14개 보조 웹 링크.
- `manifest/sources.json` / `.csv`: 경로, 원본 권위, 확인 상태, 페이지 수, 대상 폴더.
- `links/pdf` / `links/web`: Windows 인터넷 바로가기. 다른 OS는 SOURCE_INDEX의 링크 이용.
- `docs/`: 원본 확보, 초기 편제, 지도/표, 정오표, Codex 검증 지침.
- `templates/`: 사람이 대조해야 할 원본 데이터 수집 양식. 비어 있는 칸을 AI로 추정하지 않는다.
- `tools/reference_manager.py`: 표준 라이브러리 기반 로컬 확보 및 감사 도구. PDF 판본의 실제 내용 검증은 별도 필요.

## 기존 프로젝트에 추가

기존 기획 ZIP을 먼저 해제한 뒤 이 ZIP 내부의 `reference_pack/` 디렉터리 전체를 기존 `CNA-AI/` 바로 아래에 복사한다. 기존 24개 MD를 덮어쓰지 않는다. `reference_pack/.local/`은 git에서 제외한다.

프로젝트 루트에서:

```sh
python reference_pack/tools/reference_manager.py plan
python reference_pack/tools/reference_manager.py audit
```

권리가 확인된 개별 PDF를 브라우저로 다운로드해 `reference_pack/.local/originals/` 아래 manifest의 `local_path`에 저장한 뒤 `audit`를 실행한다. 또는 직접 접속이 가능한 환경에서 허용된 자료만 지정해 자동 다운로드한다.

```sh
python reference_pack/tools/reference_manager.py fetch --id land-rules --id air-logistics-rules --id errata-1979-09 --ack-rights
python reference_pack/tools/reference_manager.py audit
```

핵심 10개 전체를 접근 및 이용할 권리가 확인되었다면 `fetch --group core --ack-rights` 실행. 다른 경로는 `--group alternate` 또는 `--group history`로 명시해야 한다. 원본은 수정하거나 덮어쓰지 않는다. 실패한 항목은 `SOURCE_INDEX.md`의 대체 경로를 사람이 확인하고, 원본 자료 확보가 될 때까지 `BLOCKED` 처리한다. 네트워크 실패/파일 검증 결과는 `.local/audit.json`과 fetch 결과에 기록된다. `--ack-rights`는 라이선스 승인이나 저작권 판정을 자동으로 해주지 않는다.

`audit`의 `FILE_PRESENT`는 파일 형식 및 SHA-256 기록이 완료되었다는 뜻이지 원본 판본 승인 또는 완전성 인증이 아니다. `pdfinfo`가 PATH에 있으면 페이지 수를 검증한다. 설치되어 있지 않으면 페이지 수 검증은 `NOT_CHECKED`로 남는다.

## 우선순위

1. 육상전/항공·군수 규칙, 공식 정오표, 시나리오 확보.
2. 양측 전용표와 공통표, 지도, 카운터, 장부 확보.
3. §60 시작 배치와 §64 전체 캠페인 연결, 누락된 편제 및 증원 자료 대조.
4. 원본 PDF별 페이지·해시를 기록하고 두 명의 독립 검토를 완료하기 전 strict campaign 실행 금지.

상세 실행 절차는 `docs/05-CODEX-HANDOFF.md` 참조. 이 패키지는 데이터 확보를 지원하며 게임 엔진이나 정식 데이터셋을 완성한 것은 아니다.
