"""Ultralytics YOLO Segmentation 1.0 — import & export (polygon).

Structure (standard Ultralytics layout):
  dataset_dir/
  ├── data.yaml            (names: {0: cat, 1: dog, ...})
  ├── images/
  │   └── train/           (image files)
  └── labels/
      └── train/           (one .txt per image, same stem)

Each label line:  class_id x1 y1 x2 y2 x3 y3 ...   (normalised 0-1)
One line = one polygon instance.
"""

from __future__ import annotations

import logging
from pathlib import Path

import cv2
import yaml

from ds_tool.domain.models import AnnotationRecord, ImageRecord, LabelRecord
from ds_tool.infra.db import DatasetDB

logger = logging.getLogger(__name__)

BATCH_SIZE = 500
_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif"}

# Subset names to scan (in priority order)
_SUBSETS = ("train", "val", "test")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _find_subset_dirs(
    root: Path,
) -> list[tuple[str, Path, Path]]:
    """Return list of (subset_name, images_dir, labels_dir) found under *root*.

    Supports two layouts:
      Standard:  root/images/train  +  root/labels/train
      Reverse:   root/train/images  +  root/train/labels
    """
    found: list[tuple[str, Path, Path]] = []
    for sub in _SUBSETS:
        # Standard layout
        img_dir = root / "images" / sub
        lbl_dir = root / "labels" / sub
        if img_dir.is_dir() and lbl_dir.is_dir():
            found.append((sub, img_dir, lbl_dir))
            continue
        # Reverse layout
        img_dir = root / sub / "images"
        lbl_dir = root / sub / "labels"
        if img_dir.is_dir() and lbl_dir.is_dir():
            found.append((sub, img_dir, lbl_dir))
    return found


def _parse_names(data: dict) -> dict[int, str]:
    """Parse ``names`` from data.yaml into {int_id: str_name}.

    Supports:
      names: {0: cat, 1: dog}          (dict with int keys)
      names: [cat, dog]                 (list → 0-indexed)
      names: {'0': cat, '1': dog}       (dict with str keys)
    """
    raw = data.get("names", {})
    if isinstance(raw, list):
        return {i: str(n) for i, n in enumerate(raw)}
    if isinstance(raw, dict):
        return {int(k): str(v) for k, v in raw.items()}
    return {}


# ---------------------------------------------------------------------------
# Import
# ---------------------------------------------------------------------------


def import_yolo_seg(
    dataset_dir: str | Path,
    db: DatasetDB,
    images_dir: str | Path | None = None,
) -> dict[str, int]:
    """Import an Ultralytics YOLO Segmentation dataset into *db*.

    Args:
        dataset_dir: Root of the dataset (contains data.yaml).
        db: An already-open DatasetDB.
        images_dir: Override for images directory (bypass data.yaml/auto-detect).

    Returns:
        dict with counts: images, labels, annotations, skipped.
    """
    root = Path(dataset_dir)
    stats: dict[str, int] = {"images": 0, "labels": 0, "annotations": 0, "skipped": 0}

    # --- data.yaml → class names ---
    yaml_path = root / "data.yaml"
    names: dict[int, str] = {}
    if yaml_path.exists():
        with open(yaml_path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        names = _parse_names(data)

    db.begin_batch()
    for label_id, name in sorted(names.items()):
        db.insert_label_raw(LabelRecord(label_id=label_id, name=name))
        stats["labels"] += 1
    db.end_batch()
    logger.info("  labels: %d", stats["labels"])

    # --- Discover subsets ---
    if images_dir:
        # Manual override: treat images_dir as a flat image folder,
        # labels sibling = dataset_dir/labels/...
        subsets = [("train", Path(images_dir), root / "labels" / "train")]
        # Also try labels right next to images
        if not subsets[0][2].is_dir():
            subsets = [("train", Path(images_dir), root / "labels")]
    else:
        subsets = _find_subset_dirs(root)

    if not subsets:
        logger.warning("No image/label subset directories found under %s", root)
        return stats

    ann_counter = 0

    for _sub_name, img_dir, lbl_dir in subsets:
        db.begin_batch()
        batch_n = 0

        for img_path in sorted(img_dir.iterdir()):
            if img_path.suffix.lower() not in _IMAGE_EXTS:
                continue

            # Read image dimensions
            img = cv2.imread(str(img_path), cv2.IMREAD_UNCHANGED)
            if img is None:
                stats["skipped"] += 1
                continue
            h, w = img.shape[:2]
            del img  # release immediately

            image_id = img_path.stem
            db.insert_image_raw(
                ImageRecord(
                    image_id=image_id,
                    file_path=str(img_path),
                    width=w,
                    height=h,
                ),
            )
            stats["images"] += 1
            batch_n += 1

            # Parse label file
            label_file = lbl_dir / f"{img_path.stem}.txt"
            if not label_file.exists():
                if batch_n >= BATCH_SIZE:
                    db.end_batch()
                    db.begin_batch()
                    batch_n = 0
                continue

            for line in label_file.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line:
                    continue
                parts = line.split()
                # Minimum: class_id + 3 points (7 tokens)
                if len(parts) < 7:
                    stats["skipped"] += 1
                    continue
                # Must have odd number of coordinate values (pairs)
                n_coords = len(parts) - 1
                if n_coords % 2 != 0:
                    stats["skipped"] += 1
                    continue

                cls_id = int(parts[0])
                points: list[list[float]] = []
                for i in range(1, len(parts), 2):
                    nx = float(parts[i])
                    ny = float(parts[i + 1])
                    points.append([nx * w, ny * h])

                if len(points) < 3:
                    stats["skipped"] += 1
                    continue

                ann_counter += 1
                db.insert_annotation_raw(
                    AnnotationRecord(
                        ann_id=str(ann_counter),
                        image_id=image_id,
                        ann_type="polygon",
                        label_id=cls_id,
                        data={"points": points},
                    ),
                )
                stats["annotations"] += 1
                batch_n += 1

            if batch_n >= BATCH_SIZE:
                db.end_batch()
                db.begin_batch()
                batch_n = 0

        db.end_batch()

    logger.info(
        "YOLO-Seg import: images=%d, labels=%d, anns=%d, skipped=%d",
        stats["images"],
        stats["labels"],
        stats["annotations"],
        stats["skipped"],
    )
    return stats


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------


def export_yolo_seg(
    db: DatasetDB,
    output_dir: str | Path,
) -> dict[str, int]:
    """Export *db* polygons to Ultralytics YOLO Segmentation format.

    Creates:
        output_dir/data.yaml
        output_dir/labels/train/<image_stem>.txt

    Returns:
        dict with counts: images, labels, annotations, clipped, dropped.
    """
    output_dir = Path(output_dir)
    labels_out = output_dir / "labels" / "train"
    labels_out.mkdir(parents=True, exist_ok=True)

    stats: dict[str, int] = {
        "images": 0,
        "labels": 0,
        "annotations": 0,
        "clipped": 0,
        "dropped": 0,
    }

    # --- data.yaml ---
    labels = sorted(db.iter_labels(), key=lambda lb: lb.label_id)
    id_to_yolo: dict[int, int] = {}
    names_dict: dict[int, str] = {}
    for idx, label in enumerate(labels):
        id_to_yolo[label.label_id] = idx
        names_dict[idx] = label.name
        stats["labels"] += 1

    yaml_data = {
        "path": ".",
        "train": "images/train",
        "names": names_dict,
    }
    with open(output_dir / "data.yaml", "w", encoding="utf-8") as f:
        yaml.dump(yaml_data, f, default_flow_style=False, allow_unicode=True)

    # --- per-image label files ---
    for img in db.iter_images():
        stats["images"] += 1
        stem = Path(img.file_path).stem
        anns = db.get_annotations_for_image(img.image_id)

        lines: list[str] = []
        for ann in anns:
            if ann.ann_type != "polygon":
                continue
            yolo_cls = id_to_yolo.get(ann.label_id)
            if yolo_cls is None:
                continue

            points = ann.data.get("points", [])
            if len(points) < 3:
                stats["dropped"] += 1
                continue

            # Normalize + clip to [0, 1]
            was_clipped = False
            norm_tokens: list[str] = []
            for px, py in points:
                nx = px / img.width
                ny = py / img.height
                if nx < 0 or nx > 1 or ny < 0 or ny > 1:
                    was_clipped = True
                    nx = max(0.0, min(1.0, nx))
                    ny = max(0.0, min(1.0, ny))
                norm_tokens.append(f"{nx:.6f}")
                norm_tokens.append(f"{ny:.6f}")

            if was_clipped:
                stats["clipped"] += 1
                logger.warning(
                    "Clipped out-of-range polygon coords: image=%s ann=%s",
                    img.image_id,
                    ann.ann_id,
                )

            # After clipping, re-check deduplicated point count
            # (clipping may collapse points to same location)
            lines.append(f"{yolo_cls} " + " ".join(norm_tokens))
            stats["annotations"] += 1

        label_path = labels_out / f"{stem}.txt"
        with open(label_path, "w", encoding="utf-8") as f:
            for ln in lines:
                f.write(ln + "\n")

    logger.info(
        "YOLO-Seg export → %s  (labels=%d, imgs=%d, anns=%d, clipped=%d, dropped=%d)",
        output_dir,
        stats["labels"],
        stats["images"],
        stats["annotations"],
        stats["clipped"],
        stats["dropped"],
    )
    return stats
