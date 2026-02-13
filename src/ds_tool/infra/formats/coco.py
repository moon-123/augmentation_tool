"""COCO Instances format — streaming import (ijson) & export.

CRITICAL: import never loads the entire JSON into memory.
- images[], categories[], annotations[] are parsed element-by-element via ijson.
- Each element is converted to a domain record and inserted into SQLite immediately.
- Batch commits every BATCH_SIZE rows for performance.

Supports bbox, polygon (segmentation), and keypoints annotation types.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import ijson

from ds_tool.domain.models import AnnotationRecord, ImageRecord, LabelRecord
from ds_tool.infra.db import DatasetDB

logger = logging.getLogger(__name__)

BATCH_SIZE = 500


# ---------------------------------------------------------------------------
# Import (streaming)
# ---------------------------------------------------------------------------


def _coco_bbox_to_internal(coco_bbox: list) -> dict[str, float]:
    """Convert COCO [x, y, w, h] to internal {x_min, y_min, x_max, y_max}.

    Note: ijson yields Decimal, so we cast to float explicitly.
    """
    x, y, w, h = (float(v) for v in coco_bbox)
    return {"x_min": x, "y_min": y, "x_max": x + w, "y_max": y + h}


def _internal_bbox_to_coco(data: dict[str, float]) -> list[float]:
    """Convert internal {x_min, y_min, x_max, y_max} to COCO [x, y, w, h]."""
    x_min = data["x_min"]
    y_min = data["y_min"]
    x_max = data["x_max"]
    y_max = data["y_max"]
    return [x_min, y_min, x_max - x_min, y_max - y_min]


def _coco_seg_to_internal(seg: list) -> list[list[float]]:
    """Convert COCO segmentation (first polygon) to internal [[x,y], ...]."""
    if not seg:
        return []
    flat = [float(v) for v in seg[0]]
    return [[flat[i], flat[i + 1]] for i in range(0, len(flat) - 1, 2)]


def _internal_polygon_to_coco(points: list[list[float]]) -> list[list[float]]:
    """Convert internal [[x,y], ...] to COCO segmentation [[x1,y1,x2,y2,...]]."""
    flat: list[float] = []
    for p in points:
        flat.extend(p)
    return [flat]


def import_coco_streaming(
    json_path: str | Path,
    db: DatasetDB,
    image_root: str | Path | None = None,
) -> dict[str, int]:
    """Stream-parse a COCO JSON file and insert records into *db*.

    Creates separate AnnotationRecords for bbox, polygon, and keypoints.
    Polygon records get ann_id = "{id}_seg", keypoints = "{id}_kpt".

    Args:
        json_path: Path to the COCO instances JSON.
        db: An already-open DatasetDB.
        image_root: Optional root dir to prepend to file_name.
                    If None, file_name is stored as-is.

    Returns:
        dict with counts: {"images": N, "categories": N, "annotations": N, "skipped": N}
    """
    json_path = Path(json_path)
    image_root = Path(image_root) if image_root else None
    stats: dict[str, int] = {
        "images": 0,
        "categories": 0,
        "annotations": 0,
        "skipped": 0,
    }

    # --- Pass 1: categories (usually tiny, but still stream) ---------------
    logger.info("Streaming categories from %s", json_path.name)
    db.begin_batch()
    with open(json_path, "rb") as f:
        for cat in ijson.items(f, "categories.item"):
            db.insert_label_raw(
                LabelRecord(
                    label_id=int(cat["id"]),
                    name=cat["name"],
                    color=cat.get("color"),
                )
            )
            stats["categories"] += 1
    db.end_batch()
    logger.info("  categories: %d", stats["categories"])

    # --- Pass 2: images ----------------------------------------------------
    logger.info("Streaming images from %s", json_path.name)
    db.begin_batch()
    batch_n = 0
    with open(json_path, "rb") as f:
        for img in ijson.items(f, "images.item"):
            file_name = img["file_name"]
            fp = str(image_root / file_name) if image_root else file_name
            db.insert_image_raw(
                ImageRecord(
                    image_id=str(img["id"]),
                    file_path=fp,
                    width=int(img["width"]),
                    height=int(img["height"]),
                )
            )
            stats["images"] += 1
            batch_n += 1
            if batch_n >= BATCH_SIZE:
                db.end_batch()
                db.begin_batch()
                batch_n = 0
    db.end_batch()
    logger.info("  images: %d", stats["images"])

    # --- Pass 3: annotations -----------------------------------------------
    logger.info("Streaming annotations from %s", json_path.name)
    db.begin_batch()
    batch_n = 0
    with open(json_path, "rb") as f:
        for ann in ijson.items(f, "annotations.item"):
            ann_id = str(ann["id"])
            image_id = str(ann["image_id"])
            label_id = int(ann["category_id"])

            # Bbox (primary)
            bbox = ann.get("bbox")
            if bbox is not None and len(bbox) == 4:
                db.insert_annotation_raw(
                    AnnotationRecord(
                        ann_id=ann_id,
                        image_id=image_id,
                        ann_type="bbox",
                        label_id=label_id,
                        data=_coco_bbox_to_internal(bbox),
                    )
                )
                stats["annotations"] += 1
                batch_n += 1
            else:
                stats["skipped"] += 1

            # Polygon (optional)
            seg = ann.get("segmentation")
            if seg and isinstance(seg, list) and seg and isinstance(seg[0], list):
                points = _coco_seg_to_internal(seg)
                if len(points) >= 3:
                    db.insert_annotation_raw(
                        AnnotationRecord(
                            ann_id=f"{ann_id}_seg",
                            image_id=image_id,
                            ann_type="polygon",
                            label_id=label_id,
                            data={"points": points},
                        )
                    )
                    stats["annotations"] += 1
                    batch_n += 1

            # Keypoints (optional)
            kpts = ann.get("keypoints")
            if kpts and isinstance(kpts, list) and len(kpts) >= 3:
                kpts_float = [float(v) for v in kpts]
                num_kpts = ann.get("num_keypoints", len(kpts_float) // 3)
                db.insert_annotation_raw(
                    AnnotationRecord(
                        ann_id=f"{ann_id}_kpt",
                        image_id=image_id,
                        ann_type="keypoints",
                        label_id=label_id,
                        data={
                            "keypoints": kpts_float,
                            "num_keypoints": int(num_kpts),
                        },
                    )
                )
                stats["annotations"] += 1
                batch_n += 1

            if batch_n >= BATCH_SIZE:
                db.end_batch()
                db.begin_batch()
                batch_n = 0
    db.end_batch()
    logger.info("  annotations: %d  (skipped: %d)", stats["annotations"], stats["skipped"])

    return stats


# ---------------------------------------------------------------------------
# Export (streaming write)
# ---------------------------------------------------------------------------


def _base_ann_id(ann_id: str) -> str:
    """Strip _seg / _kpt suffix to get the original annotation id."""
    for suffix in ("_seg", "_kpt"):
        if ann_id.endswith(suffix):
            return ann_id[: -len(suffix)]
    return ann_id


def export_coco(
    db: DatasetDB,
    output_path: str | Path,
    image_root: str | Path | None = None,
) -> dict[str, int]:
    """Write a COCO-format JSON from *db*.

    Merges bbox/polygon/keypoints records with matching base IDs into
    single COCO annotation entries. Streams per-image to keep memory low.

    Returns:
        dict with counts: {"images": N, "categories": N, "annotations": N}
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    image_root = Path(image_root) if image_root else None
    stats: dict[str, int] = {"images": 0, "categories": 0, "annotations": 0}

    with open(output_path, "w", encoding="utf-8") as f:
        f.write("{\n")

        # --- categories ---
        f.write('"categories": [\n')
        first = True
        for label in db.iter_labels():
            if not first:
                f.write(",\n")
            cat: dict[str, Any] = {"id": label.label_id, "name": label.name}
            if label.color:
                cat["color"] = label.color
            f.write(json.dumps(cat, ensure_ascii=False))
            first = False
            stats["categories"] += 1
        f.write("\n],\n")

        # --- images ---
        f.write('"images": [\n')
        first = True
        for img in db.iter_images():
            if not first:
                f.write(",\n")
            file_name = img.file_path
            if image_root:
                try:
                    file_name = str(Path(img.file_path).relative_to(image_root))
                except ValueError:
                    pass
            entry: dict[str, Any] = {
                "id": _try_int(img.image_id),
                "file_name": file_name,
                "width": img.width,
                "height": img.height,
            }
            f.write(json.dumps(entry, ensure_ascii=False))
            first = False
            stats["images"] += 1
        f.write("\n],\n")

        # --- annotations (grouped by base ID per image) ---
        f.write('"annotations": [\n')
        first_ann = True

        for img in db.iter_images():
            anns = db.get_annotations_for_image(img.image_id)

            # Group annotations by base ID
            groups: dict[str, dict[str, AnnotationRecord]] = {}
            for ann in anns:
                base_id = _base_ann_id(ann.ann_id)
                if base_id not in groups:
                    groups[base_id] = {}
                groups[base_id][ann.ann_type] = ann

            for base_id, group in groups.items():
                bbox_ann = group.get("bbox")
                if bbox_ann is None:
                    continue  # need at least bbox for COCO

                if not first_ann:
                    f.write(",\n")

                coco_bbox = _internal_bbox_to_coco(bbox_ann.data)
                area = coco_bbox[2] * coco_bbox[3]
                entry: dict[str, Any] = {
                    "id": _try_int(base_id),
                    "image_id": _try_int(bbox_ann.image_id),
                    "category_id": bbox_ann.label_id,
                    "bbox": coco_bbox,
                    "area": area,
                    "iscrowd": 0,
                }

                # Merge polygon
                poly_ann = group.get("polygon")
                if poly_ann:
                    points = poly_ann.data.get("points", [])
                    entry["segmentation"] = _internal_polygon_to_coco(points)

                # Merge keypoints
                kpt_ann = group.get("keypoints")
                if kpt_ann:
                    entry["keypoints"] = kpt_ann.data.get("keypoints", [])
                    entry["num_keypoints"] = kpt_ann.data.get(
                        "num_keypoints", 0
                    )

                f.write(json.dumps(entry, ensure_ascii=False))
                first_ann = False
                stats["annotations"] += 1

        f.write("\n]\n")
        f.write("}\n")

    logger.info(
        "Exported COCO → %s  (cats=%d, imgs=%d, anns=%d)",
        output_path.name,
        stats["categories"],
        stats["images"],
        stats["annotations"],
    )
    return stats


def _try_int(val: str) -> int | str:
    """Convert to int if possible (COCO IDs are typically ints)."""
    try:
        return int(val)
    except (ValueError, TypeError):
        return val
