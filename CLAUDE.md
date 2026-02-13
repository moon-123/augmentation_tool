# CVAT Dataset Augmenter & Post-Processor — CLAUDE.md

> Claude Code 단일 진실 소스. 작업 시작 시 반드시 이 파일을 먼저 읽는다.

---

## 작업 규칙

1. 작업 시작 시 이 파일을 읽고 **현재 Gate**를 명시한다.
2. 구현은 작게 쪼개서, 테스트/샘플로 검증하며 진행한다.
3. **RAM 과부하 방지 최우선** — 한 번에 이미지 1장만 메모리에 올린다. 대용량 JSON/XML 통째 로드 금지.
4. Gate 완료 시 보고: ① 변경 요약 ② 바뀐 파일 ③ 실행/테스트 결과 ④ 리스크 → 사용자 검토 후 다음 Gate.

---

## 프로젝트 요약

CVAT Export 데이터셋을 **Import → 증강/후처리 → 재Export** 하는 **CPU 기반 Desktop EXE(UI 포함)** 툴.

---

## MVP 스코프 (Gate 0 확정)

### Import 포맷
- **COCO Instances (JSON)** — ijson 스트리밍 파싱
- **YOLO (txt per image)**
- **Pascal VOC (XML)** — iterparse 스트리밍
- CVAT for images XML (가능하면, 우선순위 낮음)

### Export 포맷
- COCO / YOLO / VOC (Import과 동일)

### 어노테이션 타입
- **MVP: bbox만** (내부 표현: `x_min, y_min, x_max, y_max` float)
- Polygon / Keypoints / Mask → Gate 5에서 확장

### 증강 (MVP)
- Flip(H/V), Rotate(90°/180°/270° + 소각도 affine), Scale/Resize, Crop/Pad
- 밝기/대비/색조 (어노테이션 무관)
- 비선형 변환(Elastic/Perspective) 제외

### 후처리 (MVP)
- bbox 이미지 경계 클립
- 최소 면적/크기 필터
- 클래스 매핑/병합/삭제
- 중복 제거 (IoU 기반, 옵션)
- train/val/test split (seed 기반)

### RAM 전략
- Import → **SQLite 온디스크 인덱스**로 저장 (메모리 X)
- 처리 시 이미지 1장씩 로드 → 처리 → 디스크 기록 → 메모리 해제
- 파이프라인: 스트리밍 + bounded queue, prefetch 제한
- 기본 `max_workers = 1` (옵션 2~4)

---

## 목표 / 비목표

| 목표 | 비목표 |
|------|--------|
| 여러 포맷 Import/Export | 웹 서비스/서버 배포 |
| 어노테이션(bbox) 일관성 유지 | 모델 학습/추론/Auto-labeling |
| Desktop UI (PySide6) → EXE | GPU 필수 기능 |
| CPU-only, RAM 안정성 우선 | |

---

## 기술 스택

| 영역 | 선택 |
|------|------|
| UI | PySide6 (Qt for Python) |
| 이미지 처리 | OpenCV (opencv-python-headless) |
| 증강 보조 | Albumentations (옵션, bbox 동반) |
| JSON 스트리밍 | ijson |
| XML 스트리밍 | xml.etree.ElementTree.iterparse |
| 내부 인덱스 | sqlite3 (표준 라이브러리) |
| 설정 | pydantic |
| 로깅 | logging + RotatingFileHandler |
| 테스트 | pytest |
| Lint/Format | ruff |
| 패키징 | PyInstaller |

---

## 아키텍처 (4레이어)

```
UI Layer (PySide6)          — 설정, 미리보기, 실행/취소, 로그
Application Layer           — ImportDataset, RunPipeline, ExportDataset, PreviewSample
Domain Layer (순수 로직)     — 데이터 모델, affine 변환, 후처리 규칙
Infrastructure Layer        — 포맷별 I/E, SQLite, 이미지 I/O (OpenCV)
```

---

## 내부 데이터 모델

### 엔티티
- `ImageRecord`: image_id, file_path, width, height
- `AnnotationRecord`: ann_id, image_id, type, label_id, data_json

### SQLite 스키마
```sql
images    (image_id TEXT PK, file_path TEXT, width INT, height INT)
labels    (label_id INT PK, name TEXT, color TEXT NULL)
annotations (ann_id TEXT PK, image_id TEXT, type TEXT, label_id INT, data_json TEXT)
-- INDEX: annotations(image_id), annotations(label_id)
```

---

## 처리 파이프라인

```
SQLite에서 이미지 1개 fetch
  → 이미지 로드 (OpenCV)
  → 어노테이션 로드
  → 후처리 (clip/filter/mapping)
  → 증강 (선택)
  → 결과 이미지+어노테이션 디스크 기록
  → 메모리 해제 → 다음
```

---

## 레포 구조

```
repo/
├── CLAUDE.md
├── README.md
├── DECISIONS.md
├── pyproject.toml
├── src/
│   └── ds_tool/
│       ├── app/          # use cases
│       ├── domain/       # models + transforms
│       ├── infra/        # import/export + sqlite + image io
│       ├── ui/           # PySide6
│       └── cli.py
├── tests/
│   ├── assets/           # tiny sample datasets
│   ├── test_transforms.py
│   └── test_import_export.py
└── docs/
```

---

## Review Gates

### Gate 0 — 스펙 확정 (문서)
- [x] MVP Import/Export 포맷 확정 (COCO/YOLO/VOC)
- [x] 어노테이션 타입 범위 확정 (MVP: bbox만)
- [x] 메모리 우선 설계 확정 (스트리밍 + SQLite)
- 산출물: `CLAUDE.md`, `README.md`, `DECISIONS.md`

### Gate 1 — 코어 스켈레톤 + SQLite 인덱스
- [x] 프로젝트 구조 + ruff/pytest 설정
- [x] SQLite 스키마 + CRUD + 샘플 데이터 로딩
- [x] 1장 이미지 처리 루프(더미) 구현

### Gate 2 — COCO Import/Export (스트리밍)
- [x] ijson 기반 COCO import → SQLite
- [x] SQLite → COCO export
- [x] 100k annotation에서도 전체 로드 없이 동작 확인

### Gate 3 — 후처리 + BBox 증강 (affine)
- [x] bbox clip/filter/label mapping
- [x] flip/rotate/resize/crop (최소 3개)
- [x] 유닛테스트 수학적 정확성 검증

### Gate 4 — UI MVP (Load/Preview/Run)
- [x] 폴더/포맷 선택 + 실행
- [x] 이미지 프리뷰 + bbox 오버레이
- [x] 진행률/취소/로그

### Gate 5 — 포맷 확장 + Polygon/Keypoints
- [x] VOC/YOLO/CVAT XML import/export 추가
- [x] polygon 변환/클리핑
- [x] keypoints 변환

### Gate 6 — 패키징/배포
- [x] PyInstaller EXE 빌드 확인
- [x] README 설치/실행/주의사항 정리

---

## 보안
- 모든 데이터는 로컬 처리, 네트워크 통신 없음
- 로그 민감 정보 마스킹 옵션 제공
