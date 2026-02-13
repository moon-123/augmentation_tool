"""Tests for polygon utilities and transforms (Gate 5)."""

from __future__ import annotations

from ds_tool.domain.polygon import (
    clip_polygon_to_rect,
    polygon_area,
    polygon_bounding_box,
)
from ds_tool.domain.transforms import transform_polygon


class TestPolygonArea:
    def test_triangle(self):
        # Right triangle with legs 10 and 10 → area = 50
        pts = [[0, 0], [10, 0], [0, 10]]
        assert abs(polygon_area(pts) - 50.0) < 1e-6

    def test_square(self):
        pts = [[0, 0], [10, 0], [10, 10], [0, 10]]
        assert abs(polygon_area(pts) - 100.0) < 1e-6

    def test_rectangle(self):
        pts = [[5, 5], [25, 5], [25, 15], [5, 15]]
        assert abs(polygon_area(pts) - 200.0) < 1e-6

    def test_degenerate(self):
        # Line (2 points) → area 0
        assert polygon_area([[0, 0], [10, 10]]) == 0.0
        # Single point
        assert polygon_area([[5, 5]]) == 0.0
        # Empty
        assert polygon_area([]) == 0.0


class TestPolygonBoundingBox:
    def test_triangle(self):
        pts = [[10, 20], [50, 30], [30, 60]]
        bb = polygon_bounding_box(pts)
        assert bb["x_min"] == 10.0
        assert bb["y_min"] == 20.0
        assert bb["x_max"] == 50.0
        assert bb["y_max"] == 60.0

    def test_empty(self):
        bb = polygon_bounding_box([])
        assert bb["x_min"] == 0.0


class TestClipPolygon:
    def test_fully_inside(self):
        pts = [[10, 10], [20, 10], [20, 20], [10, 20]]
        clipped = clip_polygon_to_rect(pts, 0, 0, 100, 100)
        assert len(clipped) == 4
        assert clipped == pts

    def test_fully_outside(self):
        pts = [[200, 200], [300, 200], [300, 300], [200, 300]]
        clipped = clip_polygon_to_rect(pts, 0, 0, 100, 100)
        assert len(clipped) == 0

    def test_partial_clip_right(self):
        # Square 50-150 x 50-50 → clip to 0-100 → right side clipped to 100
        pts = [[50, 10], [150, 10], [150, 50], [50, 50]]
        clipped = clip_polygon_to_rect(pts, 0, 0, 100, 100)
        assert len(clipped) == 4
        # All x values should be ≤ 100
        for p in clipped:
            assert p[0] <= 100.0 + 1e-9
            assert p[0] >= 0.0 - 1e-9

    def test_triangle_half_clip(self):
        """Triangle crossing the left boundary."""
        pts = [[-10, 0], [10, 0], [0, 20]]
        clipped = clip_polygon_to_rect(pts, 0, 0, 100, 100)
        # Should be clipped at x=0
        for p in clipped:
            assert p[0] >= 0.0 - 1e-9

    def test_clip_preserves_area_inside(self):
        """A polygon fully inside should have unchanged area."""
        pts = [[10, 10], [90, 10], [90, 90], [10, 90]]
        clipped = clip_polygon_to_rect(pts, 0, 0, 100, 100)
        assert abs(polygon_area(clipped) - polygon_area(pts)) < 1e-6


class TestTransformPolygon:
    def test_translation(self):
        mat = [[1, 0, 10], [0, 1, 20], [0, 0, 1]]
        pts = [[0, 0], [5, 0], [5, 5], [0, 5]]
        result = transform_polygon(mat, pts)
        assert result == [[10, 20], [15, 20], [15, 25], [10, 25]]

    def test_scale(self):
        mat = [[2, 0, 0], [0, 3, 0], [0, 0, 1]]
        pts = [[10, 10], [20, 10], [20, 20]]
        result = transform_polygon(mat, pts)
        assert result == [[20, 30], [40, 30], [40, 60]]

    def test_flip_h(self):
        """Horizontal flip of a polygon (width=100)."""
        mat = [[-1, 0, 100], [0, 1, 0], [0, 0, 1]]
        pts = [[10, 20], [30, 20], [30, 40], [10, 40]]
        result = transform_polygon(mat, pts)
        assert result == [[90, 20], [70, 20], [70, 40], [90, 40]]

    def test_empty_polygon(self):
        mat = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
        assert transform_polygon(mat, []) == []
