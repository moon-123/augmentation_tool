# ds-tool — CVAT Dataset Augmenter & Post-Processor

CVAT에서 Export한 데이터셋을 **Import → 증강/후처리 → 재Export** 하는 CPU 기반 Desktop 도구.

## 핵심 특징

- **다중 포맷 지원**: COCO / YOLO / Pascal VOC / CVAT XML / YOLO Seg (Ultralytics Segmentation) Import & Export
- **BBox + Polygon 증강**: Flip, Rotate, Scale, 밝기/대비 등 — 어노테이션 자동 변환
- **후처리**: 경계 클립, 최소 크기 필터, 클래스 매핑, train/val/test split
- **RAM 안전**: 이미지 1장씩 스트리밍 처리, SQLite 온디스크 인덱스 (대용량 JSON 통째 로드 없음)
- **Desktop UI**: PySide6 기반 GUI + 미리보기 + 진행률/취소
- **EXE 배포**: PyInstaller로 단일 실행 파일 패키징

## 요구 사항

- Python 3.10+
- Windows 10+ (EXE 대상)
- CPU only (GPU 불필요)

## 설치 (개발)

```bash
# 레포 클론
git clone <repo-url>
cd ds-tool

# 가상환경
python -m venv .venv
.venv\Scripts\activate   # Windows

# 의존성
pip install -e ".[dev]"
```

## 실행

### GUI (PySide6 필요)
```bash
pip install -e ".[ui]"   # PySide6 설치
python -m ds_tool         # GUI 실행
```

GUI 사용법:
1. **Input** — 포맷 선택 (COCO/YOLO/VOC/CVAT XML/YOLO Seg) + 데이터 경로 지정
2. **Output** — 출력 포맷 선택 + 결과 저장 디렉토리 선택
3. **Preview** — 첫 이미지 + bbox 오버레이 미리보기 (체크박스로 토글)
4. **Run** — 백그라운드에서 파이프라인 실행 (진행률 + 로그)
5. **Cancel** — 현재 이미지 처리 완료 후 안전 중단

### Augmentation 패널

GUI 좌측 **Augmentation** 체크박스를 활성화하면 증강 설정 패널이 나타납니다.

- **Seed** — 재현성을 위한 정수 (빈칸 = 랜덤)
- **Repeat** — 원본 이미지당 증강 복사본 수 (1 = 원본만)
- **Geometry** — Flip H, Rotate (소각도), Scale (캔버스 고정)
- **Photometric** — Brightness, Contrast
- **Postprocess** — bbox 클립, 최소 면적/너비/높이 필터

각 증강은 개별 확률(p)로 독립 적용됩니다.
**Preview Aug** 버튼으로 증강 결과를 미리 확인할 수 있습니다 (디스크 저장 없음).

### YOLO Seg (Ultralytics Segmentation) 포맷 참고
- `data.yaml` + `images/<subset>/` + `labels/<subset>/` 구조 (Ultralytics YOLO Segmentation 1.0)
- Export 시 polygon 좌표가 [0,1] 범위를 초과하면 자동 클립 후 경고 로그를 남깁니다.

### CLI
```bash
python -m ds_tool run --input <이미지폴더> --output <출력폴더>
```

### EXE 빌드

```powershell
# 빌드 스크립트 사용 (권장)
.\scripts\build_exe.ps1

# 또는 수동 빌드
pip install pyinstaller
pyinstaller ds_tool.spec --noconfirm --clean
```

빌드 결과: `dist\ds_tool\ds_tool.exe` (onedir 모드)

```bash
dist\ds_tool\ds_tool.exe
```

자세한 패키징/배포/트러블슈팅 가이드: [docs/packaging.md](docs/packaging.md)

### Linux 서버 배포 (CLI)
```bash
pip install .              # PySide6 없이 CLI만 설치
ds-tool run --input <입력폴더> --output <출력폴더>
```

자세한 Linux 배포/wheel/Docker 가이드: [docs/deploy_linux.md](docs/deploy_linux.md)

## 프로젝트 구조

```
repo/
├── CLAUDE.md            # 개발 에이전트 스펙 (단일 진실 소스)
├── DECISIONS.md         # 아키텍처 결정 기록
├── README.md
├── pyproject.toml
├── ds_tool.spec         # PyInstaller 빌드 설정 (Windows GUI)
├── ds_tool_linux.spec   # PyInstaller 빌드 설정 (Linux CLI)
├── Dockerfile           # Docker 이미지 정의
├── scripts/
│   ├── build_exe.ps1    # Windows EXE 빌드 스크립트
│   └── build_linux.sh   # Linux 바이너리 빌드 스크립트
├── src/
│   └── ds_tool/
│       ├── app/         # Use cases (Import, Run, Export, Preview)
│       ├── domain/      # 순수 로직 — 모델, affine 변환, polygon, 후처리
│       ├── infra/       # 포맷별 I/E (COCO/YOLO/VOC/CVAT), SQLite, 이미지 I/O
│       ├── ui/          # PySide6 UI
│       └── cli.py       # CLI 엔트리포인트
├── tests/
│   └── assets/          # 소규모 샘플 데이터셋
└── docs/
    ├── packaging.md     # Windows EXE 패키징 가이드
    ├── deploy_linux.md  # Linux 배포/wheel 가이드
    └── folder_guide.md  # 포맷별 폴더 지정 가이드
```

## 처리 흐름

```
[Input 폴더/ZIP]
  → 포맷 감지 (COCO/YOLO/VOC)
  → 스트리밍 파싱 → SQLite 인덱스 저장
  → 이미지 1장씩:
      로드 → 후처리 → 증강 → 디스크 기록 → 메모리 해제
  → Export (원하는 포맷)
  → 통계 리포트
```

## 기술 스택

| 영역 | 도구 |
|------|------|
| UI | PySide6 |
| 이미지 처리 | OpenCV (headless) |
| JSON 스트리밍 | ijson |
| XML 파싱 | iterparse |
| 내부 DB | sqlite3 |
| 설정 | pydantic |
| 테스트 | pytest |
| Lint | ruff |
| 패키징 | PyInstaller |

## 테스트

```bash
pytest tests/ -v
```

## 라이선스

TBD
