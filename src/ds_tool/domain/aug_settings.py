"""Augmentation settings model — pure dataclass, no I/O."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class AugSettings:
    """All augmentation parameters configurable from the UI.

    When ``enabled`` is False the pipeline produces originals only.
    Probability fields range [0.0, 1.0].
    """

    # Master toggle
    enabled: bool = False
    seed: int | None = None
    repeat: int = 1  # augmented copies per source image

    # -- Geometry (bbox transform required) --
    flip_h_enabled: bool = False
    flip_h_p: float = 0.5

    rotate_enabled: bool = False
    rotate_p: float = 0.3
    rotate_deg_min: float = -10.0
    rotate_deg_max: float = 10.0

    scale_enabled: bool = False
    scale_p: float = 0.5
    scale_min: float = 0.8
    scale_max: float = 1.2

    # -- Photometric (no bbox change) --
    brightness_enabled: bool = False
    brightness_p: float = 0.2
    brightness_delta: float = 0.15  # fraction of 255 (±15 %)

    contrast_enabled: bool = False
    contrast_p: float = 0.2
    contrast_min: float = 0.8
    contrast_max: float = 1.2

    # -- Post-process thresholds --
    clip_bbox: bool = True
    min_area: float = 300.0
    min_w: float = 8.0
    min_h: float = 8.0
    drop_invalid: bool = True

    # ------------------------------------------------------------------
    def validate(self) -> list[str]:
        """Return a list of error strings.  Empty list = valid."""
        errors: list[str] = []
        if self.repeat < 1:
            errors.append("repeat must be >= 1")

        for name in (
            "flip_h_p", "rotate_p", "scale_p", "brightness_p", "contrast_p",
        ):
            val = getattr(self, name)
            if not (0.0 <= val <= 1.0):
                errors.append(f"{name} must be in [0.0, 1.0], got {val}")

        if self.rotate_deg_min > self.rotate_deg_max:
            errors.append("rotate_deg_min must be <= rotate_deg_max")
        if self.scale_min > self.scale_max:
            errors.append("scale_min must be <= scale_max")
        if self.scale_min <= 0:
            errors.append("scale_min must be > 0")
        if self.contrast_min > self.contrast_max:
            errors.append("contrast_min must be <= contrast_max")
        if self.contrast_min <= 0:
            errors.append("contrast_min must be > 0")
        if self.brightness_delta < 0:
            errors.append("brightness_delta must be >= 0")
        if self.min_area < 0:
            errors.append("min_area must be >= 0")
        if self.min_w < 0:
            errors.append("min_w must be >= 0")
        if self.min_h < 0:
            errors.append("min_h must be >= 0")
        return errors
