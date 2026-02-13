"""Tests for keypoints transforms (Gate 5)."""

from __future__ import annotations

from ds_tool.domain.transforms import transform_keypoints


class TestTransformKeypoints:
    def test_translation(self):
        mat = [[1, 0, 10], [0, 1, 20], [0, 0, 1]]
        kpts = [5.0, 5.0, 2.0, 15.0, 15.0, 1.0, 0.0, 0.0, 0.0]
        result = transform_keypoints(mat, kpts)
        # Point 1: (5,5) → (15,25), v=2
        assert abs(result[0] - 15.0) < 1e-6
        assert abs(result[1] - 25.0) < 1e-6
        assert result[2] == 2.0
        # Point 2: (15,15) → (25,35), v=1
        assert abs(result[3] - 25.0) < 1e-6
        assert abs(result[4] - 35.0) < 1e-6
        assert result[5] == 1.0
        # Point 3: v=0 → unchanged
        assert result[6] == 0.0
        assert result[7] == 0.0
        assert result[8] == 0.0

    def test_scale(self):
        mat = [[2, 0, 0], [0, 2, 0], [0, 0, 1]]
        kpts = [10.0, 20.0, 2.0]
        result = transform_keypoints(mat, kpts)
        assert abs(result[0] - 20.0) < 1e-6
        assert abs(result[1] - 40.0) < 1e-6
        assert result[2] == 2.0

    def test_out_of_bounds_clears_visibility(self):
        """Point that moves outside image bounds should get v=0."""
        mat = [[1, 0, -100], [0, 1, 0], [0, 0, 1]]  # shift left by 100
        kpts = [50.0, 50.0, 2.0]  # will move to (-50, 50)
        result = transform_keypoints(mat, kpts, img_w=100, img_h=100)
        assert result[2] == 0.0  # visibility cleared

    def test_inside_bounds_keeps_visibility(self):
        mat = [[1, 0, 10], [0, 1, 10], [0, 0, 1]]
        kpts = [5.0, 5.0, 2.0]  # moves to (15, 15)
        result = transform_keypoints(mat, kpts, img_w=100, img_h=100)
        assert result[2] == 2.0  # visibility preserved

    def test_zero_visibility_unchanged(self):
        """Points with v=0 should not be transformed."""
        mat = [[1, 0, 999], [0, 1, 999], [0, 0, 1]]
        kpts = [5.0, 5.0, 0.0]
        result = transform_keypoints(mat, kpts)
        assert result[0] == 5.0
        assert result[1] == 5.0
        assert result[2] == 0.0

    def test_flip_h(self):
        """Horizontal flip (width=100)."""
        mat = [[-1, 0, 100], [0, 1, 0], [0, 0, 1]]
        kpts = [20.0, 30.0, 2.0, 80.0, 50.0, 1.0]
        result = transform_keypoints(mat, kpts)
        assert abs(result[0] - 80.0) < 1e-6
        assert abs(result[1] - 30.0) < 1e-6
        assert abs(result[3] - 20.0) < 1e-6
        assert abs(result[4] - 50.0) < 1e-6

    def test_empty_keypoints(self):
        mat = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
        assert transform_keypoints(mat, []) == []
