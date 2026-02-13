# 포맷별 폴더 지정 가이드

ds-tool GUI에서 **Input** 그룹의 두 필드를 어떻게 채워야 하는지 포맷별로 설명합니다.

| GUI 필드 | 설명 |
|----------|------|
| **첫 번째 필드** (Dataset dir / JSON / XML) | 데이터셋 루트 경로 또는 어노테이션 파일 |
| **두 번째 필드** (Image root / Images dir) | 이미지가 있는 폴더 (선택사항) |

---

## 1. COCO

**GUI 필드**
- `COCO JSON:` — `instances_default.json` 같은 어노테이션 JSON 파일 선택
- `Image root:` — 이미지 폴더 (선택). 비워두면 JSON 내부의 `file_name`을 그대로 사용

**예상 구조**
```
export_coco/
├── instances_default.json     ← 첫 번째 필드에서 이 파일 선택
└── images/
    ├── img_001.jpg
    ├── img_002.jpg
    └── ...                    ← 두 번째 필드에서 images/ 선택
```

**주의사항**
- COCO JSON 내부 `file_name`이 상대경로면 `Image root`를 반드시 지정
- 폴더명 제한 없음 — JSON 파일과 이미지 폴더만 올바르면 됨

---

## 2. YOLO (Detection)

**GUI 필드**
- `Dataset dir:` — 데이터셋 루트 폴더
- `Images dir:` — 이미지 폴더 (선택). 비워두면 `Dataset dir / images` 자동 사용

**예상 구조 (기본)**
```
my_yolo/                       ← 첫 번째 필드에서 이 폴더 선택
├── classes.txt                # 클래스명 (한 줄에 하나)
├── images/                    # 이미지 파일 (flat)
│   ├── img_001.jpg
│   └── img_002.jpg
└── labels/                    # 라벨 txt (이미지와 같은 이름)
    ├── img_001.txt
    └── img_002.txt
```

**고정 이름**
| 항목 | 고정 이름 | 변경 가능? |
|------|-----------|-----------|
| 이미지 폴더 | `images/` | `Images dir` 필드로 오버라이드 가능 |
| 라벨 폴더 | `labels/` | 변경 불가 (고정) |
| 클래스 파일 | `classes.txt` | 변경 불가 (고정) |

**주의사항**
- **Train/Val 서브폴더 없음**: YOLO Detection은 `images/` 아래가 flat 구조여야 합니다
- `images/train/`, `images/val/` 같은 하위 구조는 지원하지 않습니다
- Train/Val이 별도 폴더면 각각 따로 Import하세요

---

## 3. VOC (Pascal VOC)

**GUI 필드**
- `Annotations dir:` — XML 어노테이션 파일들이 있는 폴더
- `Image root:` — 이미지 폴더 (선택). 비워두면 XML 내부의 `<filename>`을 그대로 사용

**예상 구조**
```
my_voc/
├── Annotations/               ← 첫 번째 필드에서 이 폴더 선택
│   ├── img_001.xml
│   └── img_002.xml
└── JPEGImages/                ← 두 번째 필드에서 이 폴더 선택
    ├── img_001.jpg
    └── img_002.jpg
```

**주의사항**
- 폴더명 제한 없음 — `Annotations/`나 `JPEGImages/`는 관례일 뿐, 아무 이름이나 가능
- XML 파일이 있는 폴더만 정확히 지정하면 됨
- XML 내부 `<filename>` 태그에 상대경로가 있으면 `Image root`를 지정

---

## 4. CVAT XML

**GUI 필드**
- `CVAT XML:` — CVAT에서 Export한 XML 파일 선택
- `Image root:` — 이미지 폴더 (선택)

**예상 구조**
```
export_cvat/
├── annotations.xml            ← 첫 번째 필드에서 이 파일 선택
└── images/
    ├── img_001.jpg
    └── img_002.jpg            ← 두 번째 필드에서 images/ 선택
```

**주의사항**
- COCO와 같은 패턴: 파일 하나 + 이미지 폴더
- 폴더명 제한 없음

---

## 5. YOLO Seg (Ultralytics Segmentation 1.0)

**GUI 필드**
- `Dataset dir:` — 데이터셋 루트 폴더 (`data.yaml`이 있는 곳)
- `Images dir:` — 이미지 폴더 (선택). 비워두면 자동 탐색

**예상 구조 — 표준 레이아웃 (Standard)**
```
my_yolo_seg/                   ← 첫 번째 필드에서 이 폴더 선택
├── data.yaml                  # names: {0: cat, 1: dog}
├── images/
│   ├── train/                 # ✅ 자동 인식
│   │   ├── img_001.jpg
│   │   └── img_002.jpg
│   ├── val/                   # ✅ 자동 인식
│   │   └── img_003.jpg
│   └── test/                  # ✅ 자동 인식
│       └── img_004.jpg
└── labels/
    ├── train/
    │   ├── img_001.txt
    │   └── img_002.txt
    ├── val/
    │   └── img_003.txt
    └── test/
        └── img_004.txt
```

**예상 구조 — 역순 레이아웃 (Reverse)**
```
my_yolo_seg/                   ← 첫 번째 필드에서 이 폴더 선택
├── data.yaml
├── train/
│   ├── images/                # ✅ 자동 인식
│   │   └── img_001.jpg
│   └── labels/
│       └── img_001.txt
├── val/
│   ├── images/                # ✅ 자동 인식
│   │   └── img_003.jpg
│   └── labels/
│       └── img_003.txt
└── test/
    ├── images/
    └── labels/
```

**자동 Subset 탐색**

`Images dir`를 비워두면 아래 순서로 자동 탐색합니다:

| 순서 | 표준 레이아웃 | 역순 레이아웃 |
|------|-------------|-------------|
| 1 | `images/train` + `labels/train` | `train/images` + `train/labels` |
| 2 | `images/val` + `labels/val` | `val/images` + `val/labels` |
| 3 | `images/test` + `labels/test` | `test/images` + `test/labels` |

**고정 이름**
| 항목 | 허용되는 이름 | 변경 가능? |
|------|-------------|-----------|
| 설정 파일 | `data.yaml` | 변경 불가 |
| 이미지 폴더 | `images` | 변경 불가 (소문자) |
| 라벨 폴더 | `labels` | 변경 불가 (소문자) |
| Subset 이름 | `train`, `val`, `test` | 변경 불가 (소문자) |

**`Images dir` 수동 지정 시**
- 자동 탐색을 건너뛰고, 지정한 폴더를 단일 `train` subset으로 처리합니다
- 라벨 폴더: `Dataset dir / labels / train` → 없으면 `Dataset dir / labels` 에서 찾음

---

## 공통 FAQ

### Q: `Images dir` / `Image root`는 반드시 채워야 하나요?
**아니요.** 선택사항입니다.
- COCO / VOC / CVAT XML: 어노테이션 내부에 이미지 경로가 있으므로 보통 비워도 됩니다
- YOLO / YOLO Seg: 비워두면 `Dataset dir / images` 를 자동 사용합니다

### Q: 폴더명이 대소문자가 다르면? (Images vs images)
- **Windows**: 대소문자 무관 — `Images`도 `images`도 동작합니다
- **Linux/Mac**: 대소문자 구분 — 반드시 소문자 `images`, `labels` 사용

### Q: Train과 Validation이 별도 폴더에 있으면?
- **YOLO Seg**: 자동으로 `train`, `val`, `test` 서브폴더를 모두 찾아서 합칩니다
- **YOLO / COCO / VOC / CVAT XML**: subset 구분 없음. Train과 Val을 각각 따로 Import하세요

### Q: 이미지 확장자 제한이 있나요?
지원 확장자: `.jpg`, `.jpeg`, `.png`, `.bmp`, `.tif`, `.tiff`, `.webp`

### Q: 라벨 파일명은 이미지와 같아야 하나요?
**YOLO / YOLO Seg**: 네. `img_001.jpg` → `img_001.txt` (확장자만 `.txt`로 변경)

### Q: Export 시 폴더 구조는?
출력 폴더 아래에 각 포맷의 표준 구조가 자동 생성됩니다. YOLO Seg의 경우:
```
output/
├── data.yaml
├── images/
│   └── train/
└── labels/
    └── train/
```
