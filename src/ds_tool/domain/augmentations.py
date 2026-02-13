"""Image + annotation augmentations (flip, rotate, resize, brightness, contrast).

Each augmentation function takes (image_ndarray, list[AnnotationRecord], params)
and returns (new_image, new_annotations).
Supports bbox, polygon, and keypoints annotation types.

Seed-reproducible: callers control the random.Random instance.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any

import cv2
import numpy as np

from ds_tool.domain.aug_settings import AugSettings
from ds_tool.domain.models import AnnotationRecord
from ds_tool.domain.transforms import (
    flip_horizontal,
    rotation,
    scale,
    transform_bbox,
    transform_keypoints,
    transform_polygon,
)

# ---------------------------------------------------------------------------
# Individual augmentation ops
# ---------------------------------------------------------------------------


def apply_flip_h(
    img: np.ndarray, anns: list[AnnotationRecord]
) -> tuple[np.ndarray, list[AnnotationRecord]]:
    """Horizontal flip."""
    h, w = img.shape[:2]
    new_img = cv2.flip(img, 1)
    mat = flip_horizontal(float(w))
    new_anns = [_transform_ann(a, mat) for a in anns]
    return new_img, new_anns


def apply_rotate_90(
    img: np.ndarray, anns: list[AnnotationRecord], k: int = 1
) -> tuple[np.ndarray, list[AnnotationRecord]]:
    """Rotate by k*90 degrees counter-clockwise. k in {1, 2, 3}."""
    h, w = img.shape[:2]
    new_img = np.rot90(img, k=k)
    nh, nw = new_img.shape[:2]

    # Build the equivalent affine for bbox:
    # rot90 k=1 (CCW 90): (x,y) → (y, w-1-x) in pixel coords
    # rot90 k=2 (180):     (x,y) → (w-1-x, h-1-y)
    # rot90 k=3 (CW 90):   (x,y) → (h-1-y, x)
    # We use continuous coords (no -1) since bboxes are float boundaries.
    if k == 1:
        # 90° CCW: rotation(-90) around origin then translate
        mat = rotation(90.0, w / 2.0, h / 2.0)
        # After rotation center stays, but image dims swap → shift to fit
        # Easier to express directly:
        # new_x = y, new_y = w - x
        mat = [[0, 1, 0], [-1, 0, float(w)], [0, 0, 1]]
    elif k == 2:
        mat = [[-1, 0, float(w)], [0, -1, float(h)], [0, 0, 1]]
    elif k == 3:
        # 90° CW: new_x = h - y, new_y = x
        mat = [[0, -1, float(h)], [1, 0, 0], [0, 0, 1]]
    else:
        mat = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]

    new_anns = [_transform_ann(a, mat) for a in anns]
    return new_img, new_anns


def apply_resize(
    img: np.ndarray,
    anns: list[AnnotationRecord],
    target_w: int,
    target_h: int,
) -> tuple[np.ndarray, list[AnnotationRecord]]:
    """Resize image and scale bboxes proportionally."""
    h, w = img.shape[:2]
    new_img = cv2.resize(img, (target_w, target_h), interpolation=cv2.INTER_LINEAR)
    sx = target_w / w
    sy = target_h / h
    mat = scale(sx, sy)
    new_anns = [_transform_ann(a, mat) for a in anns]
    return new_img, new_anns


def apply_rotate_small(
    img: np.ndarray,
    anns: list[AnnotationRecord],
    angle_deg: float,
) -> tuple[np.ndarray, list[AnnotationRecord]]:
    """Small-angle rotation (arbitrary degrees). Pads to avoid cropping."""
    h, w = img.shape[:2]
    cx, cy = w / 2.0, h / 2.0

    # OpenCV rotation matrix (2x3)
    m_cv = cv2.getRotationMatrix2D((cx, cy), angle_deg, 1.0)

    # Compute new bounding size
    cos_a = abs(m_cv[0, 0])
    sin_a = abs(m_cv[0, 1])
    nw = int(w * cos_a + h * sin_a + 0.5)
    nh = int(w * sin_a + h * cos_a + 0.5)

    # Adjust the rotation matrix for the new center
    m_cv[0, 2] += (nw - w) / 2.0
    m_cv[1, 2] += (nh - h) / 2.0

    new_img = cv2.warpAffine(img, m_cv, (nw, nh), borderValue=(0, 0, 0))

    # Build 3x3 for bbox transform
    mat = [
        [m_cv[0, 0], m_cv[0, 1], m_cv[0, 2]],
        [m_cv[1, 0], m_cv[1, 1], m_cv[1, 2]],
        [0, 0, 1],
    ]
    new_anns = [_transform_ann(a, mat) for a in anns]
    return new_img, new_anns


# ---------------------------------------------------------------------------
# Canvas-fixed ops (w, h unchanged — black border for out-of-bounds)
# ---------------------------------------------------------------------------


def apply_rotate_fixed(
    img: np.ndarray,
    anns: list[AnnotationRecord],
    angle_deg: float,
) -> tuple[np.ndarray, list[AnnotationRecord]]:
    """Rotate around centre keeping canvas size unchanged."""
    h, w = img.shape[:2]
    cx, cy = w / 2.0, h / 2.0
    m_cv = cv2.getRotationMatrix2D((cx, cy), angle_deg, 1.0)
    new_img = cv2.warpAffine(img, m_cv, (w, h), borderValue=(0, 0, 0))
    mat = [
        [m_cv[0, 0], m_cv[0, 1], m_cv[0, 2]],
        [m_cv[1, 0], m_cv[1, 1], m_cv[1, 2]],
        [0, 0, 1],
    ]
    new_anns = [_transform_ann(a, mat) for a in anns]
    return new_img, new_anns


def apply_scale_fixed(
    img: np.ndarray,
    anns: list[AnnotationRecord],
    factor: float,
) -> tuple[np.ndarray, list[AnnotationRecord]]:
    """Scale around centre keeping canvas size unchanged (uniform sx=sy)."""
    h, w = img.shape[:2]
    cx, cy = w / 2.0, h / 2.0
    # M = T(cx,cy) · S(f,f) · T(-cx,-cy)
    m_cv = np.array(
        [[factor, 0, cx * (1 - factor)], [0, factor, cy * (1 - factor)]],
        dtype=np.float64,
    )
    new_img = cv2.warpAffine(img, m_cv, (w, h), borderValue=(0, 0, 0))
    mat = [
        [m_cv[0, 0], m_cv[0, 1], m_cv[0, 2]],
        [m_cv[1, 0], m_cv[1, 1], m_cv[1, 2]],
        [0, 0, 1],
    ]
    new_anns = [_transform_ann(a, mat) for a in anns]
    return new_img, new_anns


# ---------------------------------------------------------------------------
# Photometric ops (pixel-only, no annotation change)
# ---------------------------------------------------------------------------


def apply_brightness(img: np.ndarray, delta_frac: float) -> np.ndarray:
    """Adjust brightness.  *delta_frac* is a fraction of 255 (e.g. +0.15)."""
    return np.clip(
        img.astype(np.int16) + int(round(delta_frac * 255)), 0, 255,
    ).astype(np.uint8)


def apply_contrast(img: np.ndarray, factor: float) -> np.ndarray:
    """Adjust contrast by scaling deviation from the mean."""
    mean = img.mean()
    return np.clip(
        (img.astype(np.float32) - mean) * factor + mean, 0, 255,
    ).astype(np.uint8)


# ---------------------------------------------------------------------------
# Probability-based augmentation pass (driven by AugSettings)
# ---------------------------------------------------------------------------


def apply_augmentation_pass(
    img: np.ndarray,
    anns: list[AnnotationRecord],
    settings: AugSettings,
    rng: random.Random,
) -> tuple[np.ndarray, list[AnnotationRecord]]:
    """Apply one probabilistic augmentation pass.

    Each augmentation fires independently based on its ``enabled`` flag and
    probability ``p``.  The order is: flip → rotate → scale → brightness →
    contrast.
    """
    # Geometric transforms (affect annotations)
    if settings.flip_h_enabled and rng.random() < settings.flip_h_p:
        img, anns = apply_flip_h(img, anns)

    if settings.rotate_enabled and rng.random() < settings.rotate_p:
        angle = rng.uniform(settings.rotate_deg_min, settings.rotate_deg_max)
        img, anns = apply_rotate_fixed(img, anns, angle)

    if settings.scale_enabled and rng.random() < settings.scale_p:
        factor = rng.uniform(settings.scale_min, settings.scale_max)
        img, anns = apply_scale_fixed(img, anns, factor)

    # Photometric transforms (do NOT affect annotations)
    if settings.brightness_enabled and rng.random() < settings.brightness_p:
        delta = rng.uniform(-settings.brightness_delta, settings.brightness_delta)
        img = apply_brightness(img, delta)

    if settings.contrast_enabled and rng.random() < settings.contrast_p:
        factor = rng.uniform(settings.contrast_min, settings.contrast_max)
        img = apply_contrast(img, factor)

    return img, anns


# ---------------------------------------------------------------------------
# Recipe system (minimal dict-based)
# ---------------------------------------------------------------------------


@dataclass
class AugRecipe:
    """Minimal recipe: ordered list of augmentation steps."""

    steps: list[dict[str, Any]] = field(default_factory=list)
    seed: int | None = None


def apply_recipe(
    img: np.ndarray,
    anns: list[AnnotationRecord],
    recipe: AugRecipe,
) -> tuple[np.ndarray, list[AnnotationRecord]]:
    """Apply a sequence of augmentation steps.

    Each step is a dict like {"name": "flip_h"} or {"name": "resize", "w": 320, "h": 240}.
    """
    rng = random.Random(recipe.seed)

    for step in recipe.steps:
        name = step["name"]
        if name == "flip_h":
            prob = step.get("prob", 1.0)
            if rng.random() < prob:
                img, anns = apply_flip_h(img, anns)

        elif name == "rotate_90":
            k = step.get("k", 1)
            img, anns = apply_rotate_90(img, anns, k=k)

        elif name == "rotate":
            angle = step.get("angle", 0.0)
            img, anns = apply_rotate_small(img, anns, angle_deg=angle)

        elif name == "resize":
            tw = step["w"]
            th = step["h"]
            img, anns = apply_resize(img, anns, target_w=tw, target_h=th)

        else:
            raise ValueError(f"Unknown augmentation step: {name}")

    return img, anns


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _transform_ann(
    ann: AnnotationRecord,
    mat: list[list[float]],
    img_w: float = 0.0,
    img_h: float = 0.0,
) -> AnnotationRecord:
    if ann.ann_type == "bbox":
        new_data = transform_bbox(mat, ann.data)
    elif ann.ann_type == "polygon":
        new_points = transform_polygon(mat, ann.data.get("points", []))
        new_data = {"points": new_points}
    elif ann.ann_type == "keypoints":
        new_kpts = transform_keypoints(
            mat, ann.data.get("keypoints", []), img_w, img_h,
        )
        new_data = dict(ann.data)
        new_data["keypoints"] = new_kpts
    else:
        return ann
    return AnnotationRecord(
        ann_id=ann.ann_id,
        image_id=ann.image_id,
        ann_type=ann.ann_type,
        label_id=ann.label_id,
        data=new_data,
    )
