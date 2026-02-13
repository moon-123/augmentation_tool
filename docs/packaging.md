# ds-tool 패키징 가이드

## 요구사항

- Python 3.10+
- pip (최신 권장)
- PyInstaller 6.0+ (`pip install pyinstaller`)
- PySide6 6.5+ (`pip install PySide6`)
- 프로젝트 의존성 설치 완료 (`pip install -e ".[ui,dev]"`)

## 빌드 방법

### 스크립트 사용 (권장)

```powershell
.\scripts\build_exe.ps1
```

스크립트가 자동으로:
1. PyInstaller 설치 확인/설치
2. `ds_tool.spec` 기반 빌드 실행
3. 빌드 결과 검증

### 수동 빌드

```bash
pip install pyinstaller
pyinstaller ds_tool.spec --noconfirm --clean
```

## 빌드 결과

```
dist/
└── ds_tool/
    ├── ds_tool.exe          # 메인 실행 파일
    ├── python3xx.dll        # Python 런타임
    ├── PySide6/             # Qt 플러그인 + DLL
    ├── cv2/                 # OpenCV DLL
    └── ...                  # 기타 라이브러리
```

- **모드**: `onedir` (폴더 배포) — 안정성 우선
- **콘솔**: 비활성 (`console=False`) — GUI 전용 실행

## 실행

```bash
dist\ds_tool\ds_tool.exe
```

GUI가 바로 실행됩니다. CLI 모드도 지원:

```bash
dist\ds_tool\ds_tool.exe run --input <이미지폴더> --output <출력폴더>
```

## 배포

`dist\ds_tool\` 폴더 전체를 ZIP으로 압축하여 배포합니다.

```
ds-tool-v0.1.0-win64/
├── ds_tool.exe
├── (DLL/라이브러리 파일들)
└── README.txt              # (선택) 간단 사용 안내
```

배포 시 주의:
- 폴더 전체를 유지해야 합니다 (exe만 복사하면 실행 불가)
- `.venv`, `build/`, `src/` 등 개발 파일은 포함하지 않습니다

## 트러블슈팅

### PySide6 플러그인 누락

**증상**: 실행 시 "This application failed to start because no Qt platform plugin could be initialized" 오류.

**해결**:
1. `dist/ds_tool/PySide6/plugins/platforms/` 폴더에 `qwindows.dll`이 있는지 확인
2. 없으면 Python 환경의 `site-packages/PySide6/plugins/platforms/` 에서 복사
3. 또는 환경변수 설정: `set QT_PLUGIN_PATH=dist\ds_tool\PySide6\plugins`

### 백신(AV) 오탐

**증상**: EXE 파일이 바이러스로 감지됨.

**해결**:
- `onedir` 모드를 사용합니다 (`onefile`보다 오탐률 낮음)
- Windows Defender에서 `dist\ds_tool\` 폴더를 제외 설정
- 코드 사이닝 인증서가 있으면 서명 추가 (선택)

### OpenCV DLL 로딩 실패

**증상**: `ImportError: DLL load failed` (cv2 관련).

**해결**:
1. `opencv-python-headless`를 사용 중인지 확인 (headless 권장)
2. Visual C++ Redistributable 2015-2022 설치 확인
3. `dist/ds_tool/cv2/` 폴더에 DLL이 존재하는지 확인

### ijson 백엔드 문제

**증상**: `ModuleNotFoundError: No module named 'ijson.backends.python'`

**해결**: `ds_tool.spec`의 `hiddenimports`에 ijson 백엔드가 포함되어 있습니다. 문제가 지속되면:
```python
hiddenimports=[..., 'ijson.backends.python', 'ijson.backends.yajl2_c']
```

### 빌드 크기 최적화

현재는 안정성 우선 (UPX 미사용, strip 미사용). 추후 크기 최적화가 필요하면:
- `upx=True` 설정 (UPX 별도 설치 필요)
- `excludes` 목록에 불필요한 모듈 추가
- `onefile` 모드 전환 (단, AV 오탐 + 시작 시간 증가 주의)
