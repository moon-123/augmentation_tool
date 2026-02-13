"""Canonical domain models — pure dataclasses, no I/O dependencies."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class LabelRecord:
    label_id: int
    name: str
    color: str | None = None


@dataclass(frozen=True, slots=True)
class ImageRecord:
    image_id: str
    file_path: str
    width: int
    height: int


@dataclass(frozen=True, slots=True)
class AnnotationRecord:
    ann_id: str
    image_id: str
    ann_type: str  # "bbox" (MVP), future: "polygon", "keypoints", "mask"
    label_id: int
    data: dict = field(default_factory=dict)
    # bbox data example: {"x_min": 0.0, "y_min": 0.0, "x_max": 100.0, "y_max": 100.0}
