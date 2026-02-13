"""Tests for AugSettings validation, augmentation ops, and seed reproducibility."""

from __future__ import annotations

import random

import numpy as np
from ds_tool.domain.aug_settings import AugSettings
from ds_tool.domain.augmentations import (
    apply_augmentation_pass,
    apply_brightness,
    apply_contrast,
    apply_rotate_fixed,
    apply_scale_fixed,
)
from ds_tool.domain.models import AnnotationRecord

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _bb(
    xmin: float, ymin: float, xmax: float, ymax: float, aid: str = "a",
) -> AnnotationRecord:
    return AnnotationRecord(
        ann_id=aid, image_id="img", ann_type="bbox", label_id=0,
        data={"x_min": xmin, "y_min": ymin, "x_max": xmax, "y_max": ymax},
    )


def _img(h: int = 100, w: int = 200) -> np.ndarray:
    return np.full((h, w, 3), 128, dtype=np.uint8)


# ===================================================================
# 1. AugSettings.validate()
# ===================================================================

class TestAugSettingsValidation:
    def test_defaults_valid(self):
        assert AugSettings().validate() == []

    def test_repeat_zero(self):
        s = AugSettings(repeat=0)
        errs = s.validate()
        assert any("repeat" in e for e in errs)

    def test_probability_out_of_range(self):
        s = AugSettings(flip_h_p=1.5)
        errs = s.validate()
        assert any("flip_h_p" in e for e in errs)

    def test_probability_negative(self):
        s = AugSettings(rotate_p=-0.1)
        errs = s.validate()
        assert any("rotate_p" in e for e in errs)

    def test_rotate_range_inverted(self):
        s = AugSettings(rotate_deg_min=10.0, rotate_deg_max=-10.0)
        errs = s.validate()
        assert any("rotate_deg_min" in e for e in errs)

    def test_scale_min_zero(self):
        s = AugSettings(scale_min=0.0)
        errs = s.validate()
        assert any("scale_min" in e for e in errs)

    def test_scale_range_inverted(self):
        s = AugSettings(scale_min=1.5, scale_max=0.8)
        errs = s.validate()
        assert any("scale_min" in e for e in errs)

    def test_contrast_range_inverted(self):
        s = AugSettings(contrast_min=1.5, contrast_max=0.5)
        errs = s.validate()
        assert any("contrast_min" in e for e in errs)

    def test_brightness_delta_negative(self):
        s = AugSettings(brightness_delta=-0.1)
        errs = s.validate()
        assert any("brightness_delta" in e for e in errs)

    def test_min_area_negative(self):
        s = AugSettings(min_area=-10)
        errs = s.validate()
        assert any("min_area" in e for e in errs)


# ===================================================================
# 2. Seed reproducibility
# ===================================================================

class TestSeedReproducibility:
    def test_same_seed_same_result(self):
        """Identical seed + settings → identical augmented image."""
        img = _img()
        anns = [_bb(10, 10, 50, 50)]
        settings = AugSettings(
            enabled=True, seed=42,
            flip_h_enabled=True, flip_h_p=1.0,
            rotate_enabled=True, rotate_p=1.0,
            brightness_enabled=True, brightness_p=1.0,
        )

        rng1 = random.Random(42)
        out1, anns1 = apply_augmentation_pass(img.copy(), list(anns), settings, rng1)

        rng2 = random.Random(42)
        out2, anns2 = apply_augmentation_pass(img.copy(), list(anns), settings, rng2)

        np.testing.assert_array_equal(out1, out2)
        assert len(anns1) == len(anns2)
        for a, b in zip(anns1, anns2):
            assert a.data == b.data

    def test_different_seed_different_result(self):
        """Different seeds → (very likely) different output."""
        img = _img()
        anns = [_bb(10, 10, 50, 50)]
        settings = AugSettings(
            enabled=True,
            flip_h_enabled=True, flip_h_p=0.5,
            rotate_enabled=True, rotate_p=1.0,
            rotate_deg_min=-30, rotate_deg_max=30,
        )

        rng1 = random.Random(1)
        out1, _ = apply_augmentation_pass(img.copy(), list(anns), settings, rng1)

        rng2 = random.Random(9999)
        out2, _ = apply_augmentation_pass(img.copy(), list(anns), settings, rng2)

        # Extremely unlikely to be identical with different seeds
        assert not np.array_equal(out1, out2)


# ===================================================================
# 3. Canvas-fixed operations
# ===================================================================

class TestCanvasFixedOps:
    def test_rotate_fixed_shape_unchanged(self):
        img = _img(100, 200)
        anns = [_bb(10, 10, 50, 50)]
        out, _ = apply_rotate_fixed(img, anns, 15.0)
        assert out.shape == img.shape

    def test_rotate_fixed_360_inner_region(self):
        """Rotating 4×90° — inner pixels survive (borders get black fill)."""
        img = _img(64, 64)
        out = img.copy()
        anns = [_bb(10, 10, 50, 50)]
        for _ in range(4):
            out, anns = apply_rotate_fixed(out, anns, 90.0)
        # Inner region (avoiding interpolation border) stays the same
        inner = out[4:-4, 4:-4]
        assert np.allclose(inner, 128, atol=2)

    def test_scale_fixed_shape_unchanged(self):
        img = _img(100, 200)
        anns = [_bb(10, 10, 50, 50)]
        out, _ = apply_scale_fixed(img, anns, 0.5)
        assert out.shape == img.shape

    def test_scale_fixed_identity(self):
        """Scale factor=1.0 should keep the image unchanged."""
        img = _img(80, 120)
        anns = [_bb(10, 20, 30, 40)]
        out, out_anns = apply_scale_fixed(img, anns, 1.0)
        np.testing.assert_array_equal(out, img)
        assert abs(out_anns[0].data["x_min"] - 10) < 1e-4
        assert abs(out_anns[0].data["y_min"] - 20) < 1e-4

    def test_scale_fixed_bbox_math(self):
        """Scale=2.0 around center: bbox coords shift outward."""
        img = _img(100, 100)
        # bbox at center: (40, 40, 60, 60)
        anns = [_bb(40, 40, 60, 60)]
        _, out_anns = apply_scale_fixed(img, anns, 2.0)
        d = out_anns[0].data
        # Center (50,50) stays. Corners: (40-50)*2+50=30, (60-50)*2+50=70
        assert abs(d["x_min"] - 30) < 1e-4
        assert abs(d["y_min"] - 30) < 1e-4
        assert abs(d["x_max"] - 70) < 1e-4
        assert abs(d["y_max"] - 70) < 1e-4


# ===================================================================
# 4. Photometric operations
# ===================================================================

class TestPhotometric:
    def test_brightness_positive_clamp(self):
        img = np.full((10, 10, 3), 250, dtype=np.uint8)
        out = apply_brightness(img, 0.5)
        assert out.max() == 255
        assert out.dtype == np.uint8

    def test_brightness_negative_clamp(self):
        img = np.full((10, 10, 3), 5, dtype=np.uint8)
        out = apply_brightness(img, -0.5)
        assert out.min() == 0
        assert out.dtype == np.uint8

    def test_brightness_zero_unchanged(self):
        img = np.full((10, 10, 3), 128, dtype=np.uint8)
        out = apply_brightness(img, 0.0)
        np.testing.assert_array_equal(out, img)

    def test_contrast_identity(self):
        """factor=1.0 should leave image unchanged."""
        img = _img(50, 50)
        out = apply_contrast(img, 1.0)
        np.testing.assert_array_equal(out, img)

    def test_contrast_clamp(self):
        img = np.array([[[0, 128, 255]]], dtype=np.uint8)
        out = apply_contrast(img, 5.0)
        assert out.min() >= 0
        assert out.max() <= 255
        assert out.dtype == np.uint8
