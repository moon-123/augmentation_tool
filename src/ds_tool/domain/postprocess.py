"""Annotation post-processing — clip, filter, label mapping.

Supports bbox and polygon annotation types.
All functions are pure (no I/O). They operate on AnnotationRecord lists.
"""

from __future__ import annotations

from ds_tool.domain.models import AnnotationRecord
from ds_tool.domain.polygon import clip_polygon_to_rect, polygon_area


def clip_bbox(ann: AnnotationRecord, img_w: int, img_h: int) -> AnnotationRecord:
    """Clip bbox to image boundaries [0, img_w) x [0, img_h)."""
    d = ann.data
    clipped = {
        "x_min": max(0.0, min(d["x_min"], float(img_w))),
        "y_min": max(0.0, min(d["y_min"], float(img_h))),
        "x_max": max(0.0, min(d["x_max"], float(img_w))),
        "y_max": max(0.0, min(d["y_max"], float(img_h))),
    }
    return AnnotationRecord(
        ann_id=ann.ann_id,
        image_id=ann.image_id,
        ann_type=ann.ann_type,
        label_id=ann.label_id,
        data=clipped,
    )


def clip_polygon(ann: AnnotationRecord, img_w: int, img_h: int) -> AnnotationRecord:
    """Clip polygon to image boundaries using Sutherland-Hodgman."""
    points = ann.data.get("points", [])
    clipped = clip_polygon_to_rect(points, 0.0, 0.0, float(img_w), float(img_h))
    return AnnotationRecord(
        ann_id=ann.ann_id,
        image_id=ann.image_id,
        ann_type=ann.ann_type,
        label_id=ann.label_id,
        data={"points": clipped},
    )


def clip_annotation(ann: AnnotationRecord, img_w: int, img_h: int) -> AnnotationRecord:
    """Clip any annotation type to image boundaries."""
    if ann.ann_type == "bbox":
        return clip_bbox(ann, img_w, img_h)
    if ann.ann_type == "polygon":
        return clip_polygon(ann, img_w, img_h)
    return ann


def bbox_area(data: dict[str, float]) -> float:
    w = data["x_max"] - data["x_min"]
    h = data["y_max"] - data["y_min"]
    return max(0.0, w) * max(0.0, h)


def bbox_width(data: dict[str, float]) -> float:
    return max(0.0, data["x_max"] - data["x_min"])


def bbox_height(data: dict[str, float]) -> float:
    return max(0.0, data["y_max"] - data["y_min"])


def filter_by_size(
    anns: list[AnnotationRecord],
    min_area: float = 0.0,
    min_w: float = 0.0,
    min_h: float = 0.0,
) -> list[AnnotationRecord]:
    """Remove annotations whose bbox/polygon is too small."""
    result = []
    for a in anns:
        if a.ann_type == "bbox":
            if bbox_area(a.data) < min_area:
                continue
            if bbox_width(a.data) < min_w:
                continue
            if bbox_height(a.data) < min_h:
                continue
        elif a.ann_type == "polygon":
            points = a.data.get("points", [])
            if min_area > 0 and polygon_area(points) < min_area:
                continue
        result.append(a)
    return result


def remap_labels(
    anns: list[AnnotationRecord],
    label_map: dict[int, int | None],
) -> list[AnnotationRecord]:
    """Remap label_ids. If mapped to None, the annotation is dropped."""
    result = []
    for a in anns:
        if a.label_id in label_map:
            new_id = label_map[a.label_id]
            if new_id is None:
                continue  # drop
            a = AnnotationRecord(
                ann_id=a.ann_id,
                image_id=a.image_id,
                ann_type=a.ann_type,
                label_id=new_id,
                data=a.data,
            )
        result.append(a)
    return result


def clip_and_filter(
    anns: list[AnnotationRecord],
    img_w: int,
    img_h: int,
    min_area: float = 0.0,
    min_w: float = 0.0,
    min_h: float = 0.0,
) -> list[AnnotationRecord]:
    """Convenience: clip all annotations then filter by size."""
    clipped = [clip_annotation(a, img_w, img_h) for a in anns]
    return filter_by_size(clipped, min_area=min_area, min_w=min_w, min_h=min_h)
