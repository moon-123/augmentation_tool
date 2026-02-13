# ds-tool — Linux 배포 가이드

Linux 서버에서 ds-tool을 **CLI(Headless)로 설치/실행**하기 위한 가이드.
GUI(PySide6)는 Linux 기본 설치에 포함되지 않으며, 필요 시 별도 extras로 설치합니다.

---

## 1. 요구 사항

| 항목 | 버전 |
|------|------|
| Python | 3.10+ |
| pip | 최신 권장 |
| OS | Ubuntu 20.04+, Debian 11+, 또는 glibc 2.31+ 배포판 |

### 시스템 패키지 (Ubuntu/Debian)

```bash
sudo apt-get update
sudo apt-get install -y python3 python3-pip python3-venv libglib2.0-0
```

> `opencv-python-headless`가 `libglib2.0-0`을 런타임에 필요로 합니다.
> headless 버전이므로 `libGL`(mesa)은 불필요합니다.

---

## 2. 설치 방법

### A) 소스에서 직접 설치 (개발/테스트용)

```bash
git clone <repo-url>
cd ds-tool

python3 -m venv .venv
source .venv/bin/activate

pip install -e .          # CLI만 (PySide6 없음)
# pip install -e ".[ui]"  # GUI가 필요하면
# pip install -e ".[dev]" # 개발 도구 (pytest, ruff 등)
```

### B) Wheel 설치 (서버 배포용, 권장)

#### Wheel 빌드 (빌드 머신에서 1회)

```bash
# 빌드 도구 설치
pip install build

# wheel + sdist 생성
python -m build
# 결과: dist/ds_tool-0.1.0-py3-none-any.whl
#       dist/ds_tool-0.1.0.tar.gz
```

#### 서버에 설치

```bash
# wheel 파일을 서버로 복사 후:
python3 -m venv /opt/ds-tool-env
source /opt/ds-tool-env/bin/activate

pip install ds_tool-0.1.0-py3-none-any.whl
```

> `py3-none-any` — 순수 Python wheel이므로 어떤 Linux에서든 설치 가능.
> C 확장(opencv 등)은 pip가 별도 바이너리 wheel을 자동 다운로드합니다.

---

## 3. 실행

### 도움말

```bash
ds-tool --help
ds-tool run --help
```

### 파이프라인 실행

```bash
ds-tool run --input /data/images --output /data/output
```

### python -m 방식

```bash
python -m ds_tool run --input /data/images --output /data/output
```

> 인자 없이 `python -m ds_tool` 실행 시: PySide6가 없으면 안내 메시지 출력 후 종료 (에러 아님).

---

## 4. 스모크 테스트 절차

설치 후 아래 단계를 순서대로 실행하여 정상 동작을 확인합니다.

### Step 1: 엔트리포인트 확인

```bash
ds-tool --help
# 기대: usage 메시지 출력, 종료코드 0
echo $?  # 0이어야 함
```

### Step 2: python -m 확인

```bash
python -m ds_tool --help
# 기대: CLI 도움말 (--help는 CLI 경로로 분기)
```

### Step 3: Import 정상 확인 (PySide6 없이)

```bash
python -c "from ds_tool.cli import main; print('OK')"
python -c "from ds_tool.infra.db import DatasetDB; print('OK')"
python -c "from ds_tool.domain.models import ImageRecord; print('OK')"
python -c "import cv2; print('OpenCV', cv2.__version__)"
```

### Step 4: 샘플 실행 (선택)

```bash
# 테스트용 이미지 폴더 생성
mkdir -p /tmp/ds-test/input /tmp/ds-test/output
python -c "
import numpy as np, cv2
img = np.full((100,100,3), (200,150,100), dtype=np.uint8)
cv2.imwrite('/tmp/ds-test/input/test001.png', img)
"

# 파이프라인 실행
ds-tool run --input /tmp/ds-test/input --output /tmp/ds-test/output -v

# 결과 확인
ls /tmp/ds-test/output/
```

### Step 5: pytest (개발 환경)

```bash
pip install -e ".[dev]"
pytest tests/ -v
```

---

## 5. GUI 실행 (선택사항)

Linux에서 GUI가 필요한 경우 (X11/Wayland 환경):

```bash
pip install "ds-tool[ui]"    # 또는 pip install -e ".[ui]"
python -m ds_tool             # GUI 실행
```

> Headless 서버에서는 GUI 실행이 불가능합니다 (X11 디스플레이 필요).

---

## 6. Docker 배포

### 이미지 빌드

```bash
docker build -t ds-tool .
```

- 베이스: `python:3.10-slim` (~150 MB)
- 시스템 패키지: `libglib2.0-0` (opencv-python-headless 런타임 의존)
- PySide6 미포함 (CLI 전용)

### 실행

```bash
# 기본 도움말
docker run --rm ds-tool --help

# 파이프라인 실행 (볼륨 마운트)
docker run --rm \
  -v /data/input:/input:ro \
  -v /data/output:/output \
  ds-tool run --input /input --output /output
```

| 마운트 | 컨테이너 경로 | 설명 |
|--------|-------------|------|
| 입력 데이터 | `/input` | `:ro` (읽기 전용 권장) |
| 출력 결과 | `/output` | 쓰기 가능 |

### 볼륨 권한 주의

Docker 컨테이너는 기본적으로 root로 실행됩니다.
출력 파일의 소유권이 root가 되는 것을 피하려면:

```bash
docker run --rm \
  --user "$(id -u):$(id -g)" \
  -v /data/input:/input:ro \
  -v /data/output:/output \
  ds-tool run --input /input --output /output
```

### 이미지 크기 참고

| 항목 | 크기 (대략) |
|------|------------|
| python:3.10-slim (베이스) | ~150 MB |
| libglib2.0-0 | ~5 MB |
| opencv-python-headless | ~40 MB |
| 기타 Python deps | ~20 MB |
| **총 이미지 크기** | **~250 MB** |

---

## 7. PyInstaller 바이너리 (선택)

Python 설치 없이 단일 폴더로 배포하고 싶을 때 사용합니다.

### 빌드 (빌드 머신에서)

```bash
# 의존성 설치
pip install -e ".[dev]"

# 빌드 스크립트 실행
chmod +x scripts/build_linux.sh
./scripts/build_linux.sh

# 또는 수동 빌드
pyinstaller ds_tool_linux.spec --noconfirm --clean
```

### 결과물

```
dist/
└── ds-tool/
    ├── ds-tool              # 실행 파일
    ├── libpython3.10.so.1.0
    ├── cv2/
    └── ...                  # 공유 라이브러리들
```

### 실행

```bash
dist/ds-tool/ds-tool --help
dist/ds-tool/ds-tool run --input /data/images --output /data/output
```

### Windows spec과 분리한 이유

| 항목 | `ds_tool.spec` (Windows) | `ds_tool_linux.spec` (Linux) |
|------|--------------------------|------------------------------|
| 엔트리포인트 | `__main__.py` (GUI 우선) | `cli.py` (CLI 전용) |
| `console` | `False` (GUI 전용) | `True` (stdout/stderr 필수) |
| PySide6 / UI | hiddenimports에 포함 | excludes로 제외 |
| `strip` | `False` | `True` (바이너리 크기 절감) |
| 출력 이름 | `ds_tool.exe` | `ds-tool` |

엔트리포인트, 콘솔 모드, UI 포함 여부가 모두 다르므로 조건분기보다 별도 spec이 명확합니다.

### glibc 제약 (중요)

PyInstaller 바이너리는 **빌드 환경의 glibc 버전에 묶입니다.**

```
빌드: Ubuntu 22.04 (glibc 2.35)  →  실행: glibc >= 2.35 필요
빌드: Ubuntu 20.04 (glibc 2.31)  →  실행: glibc >= 2.31 필요
```

**권장**: 가장 낮은 대상 OS에서 빌드합니다.
- 최대 호환성이 필요하면 Ubuntu 20.04 컨테이너에서 빌드
- 빌드 스크립트가 glibc 버전을 출력하므로 확인 후 배포

```bash
# 예: Docker로 빌드 환경 고정
docker run --rm -v $(pwd):/app -w /app python:3.10-slim bash -c \
  "apt-get update && apt-get install -y binutils libglib2.0-0 && \
   pip install -e '.[dev]' && \
   pyinstaller ds_tool_linux.spec --noconfirm --clean"
```

### 배포

`dist/ds-tool/` 폴더 전체를 tar.gz로 압축하여 배포합니다.

```bash
cd dist && tar czf ds-tool-linux-x86_64.tar.gz ds-tool/
# 서버에서:
tar xzf ds-tool-linux-x86_64.tar.gz
./ds-tool/ds-tool --help
```

---

## 8. 트러블슈팅

### `ImportError: libglib-2.0.so.0`

```bash
sudo apt-get install libglib2.0-0
```

### `ModuleNotFoundError: No module named 'PySide6'` (CLI 실행 시)

CLI 경로에서는 PySide6가 불필요합니다. 이 에러가 CLI에서 발생하면:
- `ds-tool` 명령어를 사용하고 있는지 확인 (인자 없이 `python -m ds_tool`은 GUI를 시도)
- `ds-tool run ...` 또는 `python -m ds_tool run ...` 형태로 실행

### 경로 대소문자 문제

Linux는 파일 시스템이 case-sensitive입니다.
- YOLO/YOLO Seg 포맷: 폴더명이 반드시 소문자 `images`, `labels`, `train`, `val`, `test`
- Windows에서 만든 데이터셋을 가져올 때 대소문자 확인 필요

### OpenCV headless vs full

서버에서는 반드시 `opencv-python-headless`를 사용하세요.
`opencv-python` (full)은 `libGL.so`를 요구하며, headless 서버에서 설치가 까다롭습니다.
`pyproject.toml`의 기본 의존성이 headless를 사용하므로 별도 조치 불필요.
