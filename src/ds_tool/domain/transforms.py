"""Affine transform helpers for bbox, polygon, and keypoints.

All functions are pure — no I/O, no OpenCV dependency.
Bbox format: dict with keys x_min, y_min, x_max, y_max (floats).
Polygon format: list of [x, y] pairs.
Keypoints format: flat list [x1, y1, v1, x2, y2, v2, ...].
"""

from __future__ import annotations

import math

# ---------------------------------------------------------------------------
# Affine matrix builders (3x3 homogeneous, row-major nested lists)
# ---------------------------------------------------------------------------


def identity() -> list[list[float]]:
    return [[1, 0, 0], [0, 1, 0], [0, 0, 1]]


def translation(tx: float, ty: float) -> list[list[float]]:
    return [[1, 0, tx], [0, 1, ty], [0, 0, 1]]


def scale(sx: float, sy: float) -> list[list[float]]:
    return [[sx, 0, 0], [0, sy, 0], [0, 0, 1]]


def rotation(angle_deg: float, cx: float = 0, cy: float = 0) -> list[list[float]]:
    """Rotation around (cx, cy). Positive = counter-clockwise."""
    rad = math.radians(angle_deg)
    c, s = math.cos(rad), math.sin(rad)
    # translate → rotate → translate back
    return mat_mul(
        translation(cx, cy),
        mat_mul([[c, -s, 0], [s, c, 0], [0, 0, 1]], translation(-cx, -cy)),
    )


def flip_horizontal(width: float) -> list[list[float]]:
    """Mirror around the vertical centre line of an image of given *width*."""
    return [[-1, 0, width], [0, 1, 0], [0, 0, 1]]


def flip_vertical(height: float) -> list[list[float]]:
    """Mirror around the horizontal centre line of an image of given *height*."""
    return [[1, 0, 0], [0, -1, height], [0, 0, 1]]


# ---------------------------------------------------------------------------
# Matrix arithmetic
# ---------------------------------------------------------------------------


def mat_mul(a: list[list[float]], b: list[list[float]]) -> list[list[float]]:
    """Multiply two 3x3 matrices."""
    result = [[0.0] * 3 for _ in range(3)]
    for i in range(3):
        for j in range(3):
            for k in range(3):
                result[i][j] += a[i][k] * b[k][j]
    return result


# ---------------------------------------------------------------------------
# Point / bbox transform
# ---------------------------------------------------------------------------


def transform_point(mat: list[list[float]], x: float, y: float) -> tuple[float, float]:
    """Apply 3x3 affine to a single point."""
    nx = mat[0][0] * x + mat[0][1] * y + mat[0][2]
    ny = mat[1][0] * x + mat[1][1] * y + mat[1][2]
    return nx, ny


def transform_bbox(mat: list[list[float]], bbox: dict[str, float]) -> dict[str, float]:
    """Transform a bbox by mapping all 4 corners then taking the AABB.

    This is the correct approach for rotation / skew — the axis-aligned
    bounding box of the transformed corners.
    """
    x0, y0, x1, y1 = bbox["x_min"], bbox["y_min"], bbox["x_max"], bbox["y_max"]
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    tx = [transform_point(mat, cx, cy) for cx, cy in corners]
    xs = [p[0] for p in tx]
    ys = [p[1] for p in tx]
    return {
        "x_min": min(xs),
        "y_min": min(ys),
        "x_max": max(xs),
        "y_max": max(ys),
    }


# ---------------------------------------------------------------------------
# Polygon transform
# ---------------------------------------------------------------------------


def transform_polygon(
    mat: list[list[float]], points: list[list[float]]
) -> list[list[float]]:
    """Apply affine to each vertex of a polygon."""
    return [list(transform_point(mat, p[0], p[1])) for p in points]


# ---------------------------------------------------------------------------
# Keypoints transform
# ---------------------------------------------------------------------------


def transform_keypoints(
    mat: list[list[float]],
    keypoints: list[float],
    img_w: float = 0.0,
    img_h: float = 0.0,
) -> list[float]:
    """Transform keypoints [x1,y1,v1, x2,y2,v2, ...].

    If img_w/img_h > 0, points outside [0, img_w) x [0, img_h) get v=0.
    Visibility values (v) are preserved otherwise.
    """
    result: list[float] = []
    for i in range(0, len(keypoints) - 2, 3):
        x, y, v = keypoints[i], keypoints[i + 1], keypoints[i + 2]
        if v > 0:
            nx, ny = transform_point(mat, x, y)
            # Clip visibility if out of bounds
            if img_w > 0 and img_h > 0:
                if nx < 0 or nx >= img_w or ny < 0 or ny >= img_h:
                    v = 0.0
                    nx, ny = max(0.0, min(nx, img_w)), max(0.0, min(ny, img_h))
            result.extend([nx, ny, v])
        else:
            result.extend([x, y, v])
    return result
