# ds-tool — Linux 배포 확장 (CLAUDE_linux.md)

> Windows EXE 중심으로 개발된 ds-tool을 **Linux 서버에서 사용할 수 있도록(배포/실행)** 확장하기 위한 Claude Code 단일 진실 소스(SSOT).
>
> ✅ 반드시 `CLAUDE.md`를 1순위로 준수하며, 이 문서는 Linux 배포/운영 관점의 추가 규칙/게이트만 정의한다.
>
> 우선순위:
> 1) Linux에서 CLI(Headless) 설치/실행 가능
> 2) Docker 기반 배포(옵션)
> 3) Linux PyInstaller 바이너리 빌드(옵션, 환경 제약 명시)

---

## 0. 목표 / 비목표

### 목표 (Linux)
- Linux 서버에서 `pip install .` 또는 wheel 설치 후 **CLI로 파이프라인 실행 가능**
- Windows EXE 빌드 기능/GUI 기능은 **그대로 유지(회귀 금지)**
- GUI(PySide6)는 Linux 기본 설치 경로에서 **의존성 제외** (extras로 분리)
- 운영자 관점의 실행 방법 문서화 (README 또는 docs)
- (옵션) Dockerfile 제공
- (옵션) Linux PyInstaller 빌드 스크립트 제공

### 비목표
- Linux 서버에서 GUI 실행을 “기본 지원”으로 만들지 않는다(원하면 별도 가이드/옵션으로만).
- 원격 서버 서비스화/웹서비스화는 목표 아님.
- 모델 학습/추론/Auto-labeling 추가는 목표 아님.

---

## 1. 지원 플랫폼 정의

### 필수 지원
- Linux (예: Ubuntu 계열) + Python 3.10+
- CLI: `ds-tool run ...` / `python -m ds_tool ...` 형태

### 유지 지원(기존)
- Windows 10+:
  - GUI 실행
  - PyInstaller EXE 빌드
  - CLI 실행

---

## 2. Linux 배포 형태 (최종 산출물)

### A) pip 설치 (필수)
- `pip install .` 또는 `pip install -e .`
- 콘솔 엔트리포인트:
  - `ds-tool` 또는 `ds_tool` (프로젝트 기존 설정에 맞춤)
- Linux에서 PySide6 없이도 CLI가 ImportError 없이 동작해야 함.

### B) Wheel 빌드 (권장)
- `python -m build` → `dist/*.whl` 생성
- 서버에서 `pip install dist/<wheel>.whl`

### C) Docker (옵션)
- Dockerfile + .dockerignore
- `docker run -v ... ds-tool:latest ds-tool run ...`

### D) Linux PyInstaller 바이너리 (옵션, 주의)
- PyInstaller 산출물은 glibc/OS 의존성이 커서 “어디서든 동작” 보장이 어렵다.
- 따라서 “서버와 동일/유사한 Linux 환경”에서 빌드하거나, 컨테이너 기반으로 빌드한다.
- 문서에 제약을 반드시 명시한다.

---

## 3. 핵심 규칙 (Linux 확장 시 반드시 지킬 것)

### 3.1 UI 의존성 분리(필수)
- Linux 기본 설치 경로에서 PySide6(또는 Qt 관련)이 설치되지 않아도 CLI가 정상 실행되어야 한다.
- 즉, CLI 경로에서 `import PySide6`가 “모듈 import 시점”에 일어나면 안 된다.
- UI import는 **GUI 실행 시점에만** lazy import로 수행한다.

### 3.2 파일 경로/대소문자(필수)
- 모든 경로 처리는 `pathlib` 기반으로 통일.
- 파일명/디렉토리명 대소문자 이슈 고려 (Linux는 case-sensitive).

### 3.3 줄바꿈/리포지토리 청결(권장)
- `dist/`, `build/`, `.venv/` 등 산출물은 Git에 커밋 금지.
- (권장) `.gitattributes`로 LF 통일:
  - `* text=auto eol=lf`
  - Windows 배치/ps1은 예외 처리 가능

### 3.4 RAM 안정성(필수)
- `CLAUDE.md`의 RAM/스트리밍 원칙은 Linux에서도 그대로 유지.
- 대용량 JSON/XML 통째 로드 금지.

---

## 4. Definition of Done (DoD)

### Linux DoD (필수)
- Ubuntu(또는 CI ubuntu-latest)에서 다음이 성공:
  1) `pip install .` (또는 `pip install -e .`)
  2) `ds-tool --help` 동작
  3) 테스트 샘플로 최소 1회 `ds-tool run ...` 실행 성공(작은 샘플)
  4) `pytest` 주요 테스트 통과 (가능하면 전체)

### Docker DoD (옵션)
- `docker build` 성공
- `docker run ... ds-tool run ...` 성공

### Linux PyInstaller DoD (옵션)
- Linux 환경에서 `pyinstaller ...` 성공
- 동일 환경(또는 유사 환경)에서 바이너리 실행 성공
- 제약/권장 빌드 환경이 문서화됨

---

## 5. Linux Review Gates

> Gate 완료 보고 형식은 `CLAUDE.md`를 따른다:
> ① 변경 요약 ② 바뀐 파일 ③ 실행/테스트 결과 ④ 리스크

### Gate L0 — 문서/계획 확정
- [ ] Linux 배포 목표/범위/DoD를 이 문서에 확정
- [ ] 기존 `CLAUDE.md`와 충돌 없는지 확인
- 산출물: `CLAUDE_linux.md` (이 파일)

### Gate L1 — UI 의존성 분리 + CLI 무조건 동작
- [ ] Linux에서 PySide6 없이 `ds-tool --help`가 ImportError 없이 실행
- [ ] `pyproject.toml`의 extras 정리 (예: `.[ui]`에 PySide6)
- [ ] `python -m ds_tool` / `ds-tool` 엔트리포인트가 GUI import 없이 동작하도록 조정
- [ ] (권장) `docs/deploy_linux.md` 또는 README 섹션 추가
- 산출물: 의존성/엔트리포인트 정리 + 문서 업데이트

### Gate L2 — Linux pip/wheel 배포 경로 확정
- [ ] `python -m build`로 wheel 생성 가능 (선택: build 의존성 추가)
- [ ] Linux에서 wheel 설치 → 실행 확인
- [ ] 서버 배포 절차 문서화

### Gate L3 — Docker 배포(옵션)
- [ ] Dockerfile/.dockerignore 추가
- [ ] 볼륨 마운트 방식 실행 예시 제공
- [ ] (권장) 멀티스테이지 또는 slim 이미지

### Gate L4 — Linux PyInstaller(옵션)
- [ ] Linux 전용 빌드 스크립트(`scripts/build_linux.sh`) 또는 문서 제공
- [ ] 제약(배포 환경 의존) 명시
- [ ] 산출물 경로/실행 방법 문서화

### Gate L5 — CI(권장)
- [ ] GitHub Actions(또는 사용 CI)에서 ubuntu 테스트 수행
- [ ] 최소: `pip install .` + `pytest` + `ds-tool --help`

---

각 프롬프트에서 Claude는 항상:
- `CLAUDE.md` + `CLAUDE_linux.md`를 읽고
- “현재 Gate”를 선언하고
- 변경 전/후 리스크를 먼저 말한 뒤
- 작은 단위로 구현 + 테스트
를 수행한다.
