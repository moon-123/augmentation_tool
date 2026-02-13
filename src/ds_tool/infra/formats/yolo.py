"""YOLO format — import & export (bbox only).

YOLO structure:
  dataset_dir/
  ├── classes.txt          (one class name per line, 0-indexed)
  ├── images/              (image files)
  └── labels/              (one .txt per image, same stem)

Each label line: class_id center_x center_y width height  (normalised 0-1)
"""

from __future__ import annotations

import logging
from pathlib import Path

import cv2

from ds_tool.domain.models import AnnotationRecord, ImageRecord, LabelRecord
from ds_tool.infra.db import DatasetDB

logger = logging.getLogger(__name__)

BATCH_SIZE = 500

_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif"}


# ---------------------------------------------------------------------------
# Import
# ---------------------------------------------------------------------------


def import_yolo(
    dataset_dir: str | Path,
    db: DatasetDB,
    images_dir: str | Path | None = None,
    classes_file: str | Path | None = None,
) -> dict[str, int]:
    """Import a YOLO dataset into *db*.

    Args:
        dataset_dir: Root of the YOLO dataset (contains labels/, images/, classes.txt).
        db: An already-open DatasetDB.
        images_dir: Override for images directory (default: dataset_dir/images).
        classes_file: Override for class names file (default: dataset_dir/classes.txt).

    Returns:
        dict with counts: {"images": N, "labels": N, "annotations": N, "skipped": N}
    """
    dataset_dir = Path(dataset_dir)
    images_dir = Path(images_dir) if images_dir else dataset_dir / "images"
    classes_file = Path(classes_file) if classes_file else dataset_dir / "classes.txt"
    labels_dir = dataset_dir / "labels"

    stats: dict[str, int] = {"images": 0, "labels": 0, "annotations": 0, "skipped": 0}

    # --- classes ---
    class_names: list[str] = []
    if classes_file.exists():
        class_names = [
            line.strip() for line in classes_file.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    db.begin_batch()
    for idx, name in enumerate(class_names):
        db.insert_label_raw(LabelRecord(label_id=idx, name=name))
        stats["labels"] += 1
    db.end_batch()
    logger.info("  labels: %d", stats["labels"])

    # --- images → build stem→(path, w, h) map ---
    stem_to_info: dict[str, tuple[str, int, int]] = {}
    for img_path in sorted(images_dir.iterdir()):
        if img_path.suffix.lower() not in _IMAGE_EXTS:
            continue
        img = cv2.imread(str(img_path), cv2.IMREAD_UNCHANGED)
        if img is None:
            stats["skipped"] += 1
            continue
        h, w = img.shape[:2]
        del img  # release immediately
        stem_to_info[img_path.stem] = (str(img_path), w, h)

    # --- insert images + parse labels ---
    db.begin_batch()
    batch_n = 0
    ann_counter = 0

    for stem, (img_path, img_w, img_h) in stem_to_info.items():
        image_id = stem
        db.insert_image_raw(
            ImageRecord(image_id=image_id, file_path=img_path, width=img_w, height=img_h)
        )
        stats["images"] += 1
        batch_n += 1

        # Parse corresponding label file
        label_file = labels_dir / f"{stem}.txt"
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
            if len(parts) < 5:
                stats["skipped"] += 1
                continue

            cls_id = int(parts[0])
            cx = float(parts[1]) * img_w
            cy = float(parts[2]) * img_h
            bw = float(parts[3]) * img_w
            bh = float(parts[4]) * img_h

            x_min = cx - bw / 2.0
            y_min = cy - bh / 2.0
            x_max = cx + bw / 2.0
            y_max = cy + bh / 2.0

            ann_counter += 1
            db.insert_annotation_raw(
                AnnotationRecord(
                    ann_id=str(ann_counter),
                    image_id=image_id,
                    ann_type="bbox",
                    label_id=cls_id,
                    data={"x_min": x_min, "y_min": y_min, "x_max": x_max, "y_max": y_max},
                )
            )
            stats["annotations"] += 1
            batch_n += 1

        if batch_n >= BATCH_SIZE:
            db.end_batch()
            db.begin_batch()
            batch_n = 0

    db.end_batch()
    logger.info(
        "YOLO import: images=%d, labels=%d, anns=%d, skipped=%d",
        stats["images"],
        stats["labels"],
        stats["annotations"],
        stats["skipped"],
    )
    return stats


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------


def export_yolo(
    db: DatasetDB,
    output_dir: str | Path,
) -> dict[str, int]:
    """Export *db* to YOLO format under *output_dir*.

    Creates:
        output_dir/classes.txt
        output_dir/labels/<image_stem>.txt

    Returns:
        dict with counts: {"images": N, "labels": N, "annotations": N}
    """
    output_dir = Path(output_dir)
    labels_out = output_dir / "labels"
    labels_out.mkdir(parents=True, exist_ok=True)

    stats: dict[str, int] = {"images": 0, "labels": 0, "annotations": 0}

    # --- classes.txt (sorted by label_id, mapped to 0-based) ---
    labels = sorted(db.iter_labels(), key=lambda lb: lb.label_id)
    id_to_yolo: dict[int, int] = {}
    with open(output_dir / "classes.txt", "w", encoding="utf-8") as f:
        for idx, label in enumerate(labels):
            f.write(f"{label.name}\n")
            id_to_yolo[label.label_id] = idx
            stats["labels"] += 1

    # --- per-image label files ---
    for img in db.iter_images():
        stats["images"] += 1
        stem = Path(img.file_path).stem
        anns = db.get_annotations_for_image(img.image_id)

        lines: list[str] = []
        for ann in anns:
            if ann.ann_type != "bbox":
                continue
            d = ann.data
            yolo_cls = id_to_yolo.get(ann.label_id)
            if yolo_cls is None:
                continue

            bw = d["x_max"] - d["x_min"]
            bh = d["y_max"] - d["y_min"]
            cx = (d["x_min"] + d["x_max"]) / 2.0 / img.width
            cy = (d["y_min"] + d["y_max"]) / 2.0 / img.height
            nw = bw / img.width
            nh = bh / img.height
            lines.append(f"{yolo_cls} {cx:.6f} {cy:.6f} {nw:.6f} {nh:.6f}")
            stats["annotations"] += 1

        label_path = labels_out / f"{stem}.txt"
        with open(label_path, "w", encoding="utf-8") as f:
            for ln in lines:
                f.write(ln + "\n")

    logger.info(
        "YOLO export → %s  (labels=%d, imgs=%d, anns=%d)",
        output_dir,
        stats["labels"],
        stats["images"],
        stats["annotations"],
    )
    return stats
