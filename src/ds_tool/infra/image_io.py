"""Image I/O via OpenCV — load one image, save one image, release immediately."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np


def load_image(path: str | Path) -> np.ndarray:
    """Read a single image from disk. Raises FileNotFoundError if missing."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Image not found: {p}")
    img = cv2.imread(str(p), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"OpenCV failed to decode image: {p}")
    return img


def save_image(img: np.ndarray, path: str | Path) -> None:
    """Write a single image to disk. Creates parent dirs if needed."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    ok = cv2.imwrite(str(p), img)
    if not ok:
        raise OSError(f"Failed to write image: {p}")


def image_dimensions(img: np.ndarray) -> tuple[int, int]:
    """Return (width, height) from a loaded numpy image."""
    h, w = img.shape[:2]
    return w, h
