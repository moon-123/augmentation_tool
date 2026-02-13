"""Math verification for affine transforms + bbox augmentations (Gate 3).

All expected values are hand-calculated.
"""

from __future__ import annotations

import numpy as np
from ds_tool.domain.augmentations import (
    AugRecipe,
    apply_flip_h,
    apply_recipe,
    apply_resize,
    apply_rotate_90,
    apply_rotate_small,
)
from ds_tool.domain.models import AnnotationRecord
from ds_tool.domain.transforms import (
    flip_horizontal,
    rotation,
    scale,
    transform_bbox,
    transform_point,
    translation,
)


# Helper to build a bbox annotation quickly
def _bb(xmin: float, ymin: float, xmax: float, ymax: float, aid: str = "a") -> AnnotationRecord:
    return AnnotationRecord(
        ann_id=aid,
        image_id="img",
        ann_type="bbox",
        label_id=0,
        data={"x_min": xmin, "y_min": ymin, "x_max": xmax, "y_max": ymax},
    )


def _close(a: float, b: float, tol: float = 1e-6) -> bool:
    return abs(a - b) < tol


def _bbox_close(d: dict, xmin: float, ymin: float, xmax: float, ymax: float, tol: float = 1e-4):
    assert _close(d["x_min"], xmin, tol), f"x_min: {d['x_min']} != {xmin}"
    assert _close(d["y_min"], ymin, tol), f"y_min: {d['y_min']} != {ymin}"
    assert _close(d["x_max"], xmax, tol), f"x_max: {d['x_max']} != {xmax}"
    assert _close(d["y_max"], ymax, tol), f"y_max: {d['y_max']} != {ymax}"


# ---------------------------------------------------------------------------
# Pure transform math
# ---------------------------------------------------------------------------


class TestTransformPoint:
    def test_identity(self):
        assert transform_point([[1, 0, 0], [0, 1, 0], [0, 0, 1]], 5.0, 3.0) == (5.0, 3.0)

    def test_translation(self):
        mat = translation(10.0, -5.0)
        assert transform_point(mat, 1.0, 2.0) == (11.0, -3.0)

    def test_scale(self):
        mat = scale(2.0, 0.5)
        assert transform_point(mat, 4.0, 8.0) == (8.0, 4.0)


class TestTransformBbox:
    def test_translation(self):
        bbox = {"x_min": 10, "y_min": 20, "x_max": 50, "y_max": 60}
        mat = translation(5.0, -10.0)
        result = transform_bbox(mat, bbox)
        _bbox_close(result, 15, 10, 55, 50)

    def test_scale(self):
        bbox = {"x_min": 10, "y_min": 20, "x_max": 30, "y_max": 40}
        mat = scale(2.0, 3.0)
        result = transform_bbox(mat, bbox)
        _bbox_close(result, 20, 60, 60, 120)

    def test_flip_h(self):
        """Flip in a 100px-wide image: x → 100 - x."""
        bbox = {"x_min": 10, "y_min": 20, "x_max": 40, "y_max": 60}
        mat = flip_horizontal(100.0)
        result = transform_bbox(mat, bbox)
        # x_min=10 → 100-10=90, x_max=40 → 100-40=60, swapped → min=60, max=90
        _bbox_close(result, 60, 20, 90, 60)

    def test_rotation_180(self):
        """180° around center of 100x100 image."""
        bbox = {"x_min": 10, "y_min": 20, "x_max": 30, "y_max": 40}
        mat = rotation(180.0, 50.0, 50.0)
        result = transform_bbox(mat, bbox)
        # (10,20) → (90,80), (30,40) → (70,60)
        _bbox_close(result, 70, 60, 90, 80)


# ---------------------------------------------------------------------------
# Augmentation ops (image + bbox)
# ---------------------------------------------------------------------------


def _make_img(w: int, h: int) -> np.ndarray:
    return np.zeros((h, w, 3), dtype=np.uint8)


class TestFlipH:
    def test_bbox_coords(self):
        img = _make_img(100, 80)
        ann = _bb(10, 20, 40, 60)
        new_img, new_anns = apply_flip_h(img, [ann])
        assert new_img.shape == (80, 100, 3)
        _bbox_close(new_anns[0].data, 60, 20, 90, 60)

    def test_double_flip_identity(self):
        img = _make_img(64, 48)
        ann = _bb(5, 10, 30, 40)
        img2, anns2 = apply_flip_h(img, [ann])
        img3, anns3 = apply_flip_h(img2, anns2)
        _bbox_close(anns3[0].data, 5, 10, 30, 40)


class TestRotate90:
    def test_90_ccw(self):
        """90° CCW: 100x80 image → 80x100 image.
        Point (x,y) → (y, w-x) = (y, 100-x).
        bbox (10,20)-(40,60) → corners:
          (10,20)→(20,90), (40,20)→(20,60), (40,60)→(60,60), (10,60)→(60,90)
          AABB: (20,60)-(60,90)
        """
        img = _make_img(100, 80)
        ann = _bb(10, 20, 40, 60)
        new_img, new_anns = apply_rotate_90(img, [ann], k=1)
        assert new_img.shape == (100, 80, 3)  # dims swap
        _bbox_close(new_anns[0].data, 20, 60, 60, 90)

    def test_180(self):
        """180°: (x,y) → (w-x, h-y)."""
        img = _make_img(100, 80)
        ann = _bb(10, 20, 40, 60)
        new_img, new_anns = apply_rotate_90(img, [ann], k=2)
        assert new_img.shape == (80, 100, 3)  # same dims
        _bbox_close(new_anns[0].data, 60, 20, 90, 60)

    def test_270_ccw(self):
        """270° CCW (= 90° CW): (x,y) → (h-y, x)."""
        img = _make_img(100, 80)
        ann = _bb(10, 20, 40, 60)
        new_img, new_anns = apply_rotate_90(img, [ann], k=3)
        assert new_img.shape == (100, 80, 3)
        # (10,20)→(60,10), (40,20)→(60,40), (40,60)→(20,40), (10,60)→(20,10)
        # AABB: (20,10)-(60,40)
        _bbox_close(new_anns[0].data, 20, 10, 60, 40)

    def test_four_rotations_identity(self):
        """4x 90° should return to original bbox."""
        img = _make_img(100, 80)
        ann = _bb(10, 20, 40, 60)
        cur_img, cur_anns = img, [ann]
        for _ in range(4):
            cur_img, cur_anns = apply_rotate_90(cur_img, cur_anns, k=1)
        _bbox_close(cur_anns[0].data, 10, 20, 40, 60)


class TestResize:
    def test_scale_down(self):
        img = _make_img(100, 80)
        ann = _bb(10, 20, 50, 60)
        new_img, new_anns = apply_resize(img, [ann], target_w=50, target_h=40)
        assert new_img.shape == (40, 50, 3)
        # scale 0.5x, 0.5y
        _bbox_close(new_anns[0].data, 5, 10, 25, 30)

    def test_scale_up(self):
        img = _make_img(50, 40)
        ann = _bb(10, 10, 30, 30)
        new_img, new_anns = apply_resize(img, [ann], target_w=200, target_h=160)
        assert new_img.shape == (160, 200, 3)
        # scale 4x, 4y
        _bbox_close(new_anns[0].data, 40, 40, 120, 120)


class TestRotateSmall:
    def test_zero_angle_noop(self):
        img = _make_img(100, 80)
        ann = _bb(10, 20, 40, 60)
        new_img, new_anns = apply_rotate_small(img, [ann], angle_deg=0.0)
        assert new_img.shape[:2] == (80, 100)
        _bbox_close(new_anns[0].data, 10, 20, 40, 60, tol=0.5)

    def test_180_matches_rotate90_k2(self):
        """180° small-angle rotation should match rotate_90 k=2 bbox-wise."""
        img = _make_img(100, 80)
        ann = _bb(10, 20, 40, 60)
        _, anns_90 = apply_rotate_90(img, [ann], k=2)
        _, anns_small = apply_rotate_small(img, [ann], angle_deg=180.0)
        # Bboxes should be similar (small numerical diff from different code paths)
        for key in ("x_min", "y_min", "x_max", "y_max"):
            assert abs(anns_90[0].data[key] - anns_small[0].data[key]) < 1.5


class TestRecipe:
    def test_empty_recipe_noop(self):
        img = _make_img(100, 80)
        ann = _bb(10, 20, 40, 60)
        recipe = AugRecipe(steps=[])
        new_img, new_anns = apply_recipe(img, [ann], recipe)
        assert new_img.shape == img.shape
        _bbox_close(new_anns[0].data, 10, 20, 40, 60)

    def test_flip_then_resize(self):
        img = _make_img(100, 80)
        ann = _bb(10, 20, 40, 60)
        recipe = AugRecipe(
            steps=[
                {"name": "flip_h", "prob": 1.0},
                {"name": "resize", "w": 50, "h": 40},
            ]
        )
        new_img, new_anns = apply_recipe(img, [ann], recipe)
        assert new_img.shape == (40, 50, 3)
        # flip_h: (10,20,40,60) → (60,20,90,60)
        # resize 0.5x: (30,10,45,30)
        _bbox_close(new_anns[0].data, 30, 10, 45, 30)

    def test_seed_reproducibility(self):
        img = _make_img(100, 80)
        ann = _bb(10, 20, 40, 60)
        recipe = AugRecipe(
            steps=[{"name": "flip_h", "prob": 0.5}],
            seed=42,
        )
        _, anns1 = apply_recipe(img.copy(), [ann], recipe)
        _, anns2 = apply_recipe(img.copy(), [ann], recipe)
        assert anns1[0].data == anns2[0].data
