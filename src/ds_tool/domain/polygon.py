"""Polygon utilities — area, clipping, bounding box.

All functions are pure (no I/O, no OpenCV).
Polygon format: list of [x, y] pairs (floats).
"""

from __future__ import annotations


def polygon_area(points: list[list[float]]) -> float:
    """Signed area via Shoelace formula. Returns absolute value."""
    n = len(points)
    if n < 3:
        return 0.0
    area = 0.0
    for i in range(n):
        j = (i + 1) % n
        area += points[i][0] * points[j][1]
        area -= points[j][0] * points[i][1]
    return abs(area) / 2.0


def polygon_bounding_box(
    points: list[list[float]],
) -> dict[str, float]:
    """Axis-aligned bounding box of a polygon."""
    if not points:
        return {"x_min": 0.0, "y_min": 0.0, "x_max": 0.0, "y_max": 0.0}
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return {"x_min": min(xs), "y_min": min(ys), "x_max": max(xs), "y_max": max(ys)}


def clip_polygon_to_rect(
    points: list[list[float]],
    x_min: float,
    y_min: float,
    x_max: float,
    y_max: float,
) -> list[list[float]]:
    """Sutherland-Hodgman polygon clipping against an axis-aligned rectangle.

    Returns the clipped polygon (may be empty if fully outside).
    """
    output = list(points)

    # Clip against each edge: left, right, bottom, top
    edges: list[tuple[str, float]] = [
        ("left", x_min),
        ("right", x_max),
        ("bottom", y_min),
        ("top", y_max),
    ]

    for edge_name, edge_val in edges:
        if not output:
            break
        inp = output
        output = []
        for i in range(len(inp)):
            current = inp[i]
            prev = inp[i - 1]

            c_inside = _is_inside(current, edge_name, edge_val)
            p_inside = _is_inside(prev, edge_name, edge_val)

            if c_inside:
                if not p_inside:
                    output.append(_intersect(prev, current, edge_name, edge_val))
                output.append(current)
            elif p_inside:
                output.append(_intersect(prev, current, edge_name, edge_val))

    return output


def _is_inside(point: list[float], edge: str, val: float) -> bool:
    x, y = point[0], point[1]
    if edge == "left":
        return x >= val
    if edge == "right":
        return x <= val
    if edge == "bottom":
        return y >= val
    # top
    return y <= val


def _intersect(
    p1: list[float], p2: list[float], edge: str, val: float
) -> list[float]:
    """Compute intersection of line p1→p2 with the edge line."""
    x1, y1 = p1[0], p1[1]
    x2, y2 = p2[0], p2[1]
    dx = x2 - x1
    dy = y2 - y1

    if edge in ("left", "right"):
        if abs(dx) < 1e-12:
            return [val, y1]
        t = (val - x1) / dx
        return [val, y1 + t * dy]
    # bottom or top
    if abs(dy) < 1e-12:
        return [x1, val]
    t = (val - y1) / dy
    return [x1 + t * dx, val]
