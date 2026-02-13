"""Tests for bbox post-processing — clip, filter, label mapping (Gate 3)."""

from __future__ import annotations

from ds_tool.domain.models import AnnotationRecord
from ds_tool.domain.postprocess import (
    bbox_area,
    bbox_height,
    bbox_width,
    clip_and_filter,
    clip_bbox,
    filter_by_size,
    remap_labels,
)


def _ann(
    xmin: float,
    ymin: float,
    xmax: float,
    ymax: float,
    label_id: int = 0,
    aid: str = "a",
) -> AnnotationRecord:
    return AnnotationRecord(
        ann_id=aid,
        image_id="img",
        ann_type="bbox",
        label_id=label_id,
        data={"x_min": xmin, "y_min": ymin, "x_max": xmax, "y_max": ymax},
    )


class TestClip:
    def test_fully_inside(self):
        a = _ann(10, 20, 50, 60)
        c = clip_bbox(a, img_w=100, img_h=100)
        assert c.data == a.data

    def test_clip_right_bottom(self):
        a = _ann(80, 70, 120, 130)
        c = clip_bbox(a, img_w=100, img_h=100)
        assert c.data["x_max"] == 100.0
        assert c.data["y_max"] == 100.0
        assert c.data["x_min"] == 80.0
        assert c.data["y_min"] == 70.0

    def test_clip_left_top(self):
        a = _ann(-10, -20, 50, 60)
        c = clip_bbox(a, img_w=100, img_h=100)
        assert c.data["x_min"] == 0.0
        assert c.data["y_min"] == 0.0

    def test_fully_outside_collapses(self):
        a = _ann(200, 200, 300, 300)
        c = clip_bbox(a, img_w=100, img_h=100)
        # Both coords clipped to 100, area = 0
        assert c.data["x_min"] == 100.0
        assert c.data["x_max"] == 100.0
        assert bbox_area(c.data) == 0.0


class TestBboxMetrics:
    def test_area(self):
        assert bbox_area({"x_min": 0, "y_min": 0, "x_max": 10, "y_max": 5}) == 50.0

    def test_zero_area(self):
        assert bbox_area({"x_min": 10, "y_min": 10, "x_max": 10, "y_max": 20}) == 0.0

    def test_width_height(self):
        d = {"x_min": 5, "y_min": 10, "x_max": 25, "y_max": 40}
        assert bbox_width(d) == 20.0
        assert bbox_height(d) == 30.0


class TestFilterBySize:
    def test_area_filter(self):
        big = _ann(0, 0, 100, 100, aid="big")  # area 10000
        small = _ann(0, 0, 2, 2, aid="small")  # area 4
        result = filter_by_size([big, small], min_area=10)
        assert len(result) == 1
        assert result[0].ann_id == "big"

    def test_width_filter(self):
        wide = _ann(0, 0, 50, 10, aid="wide")  # w=50
        narrow = _ann(0, 0, 3, 100, aid="narrow")  # w=3
        result = filter_by_size([wide, narrow], min_w=5)
        assert len(result) == 1
        assert result[0].ann_id == "wide"

    def test_height_filter(self):
        tall = _ann(0, 0, 10, 50, aid="tall")  # h=50
        short = _ann(0, 0, 100, 2, aid="short")  # h=2
        result = filter_by_size([tall, short], min_h=5)
        assert len(result) == 1
        assert result[0].ann_id == "tall"

    def test_combined_filters(self):
        a = _ann(0, 0, 100, 100, aid="ok")  # area=10000, w=100, h=100
        b = _ann(0, 0, 4, 4, aid="tiny")  # area=16, w=4, h=4
        result = filter_by_size([a, b], min_area=20, min_w=5, min_h=5)
        assert len(result) == 1


class TestRemapLabels:
    def test_remap(self):
        a = _ann(0, 0, 10, 10, label_id=1, aid="a")
        b = _ann(0, 0, 10, 10, label_id=2, aid="b")
        result = remap_labels([a, b], {1: 10})
        assert result[0].label_id == 10
        assert result[1].label_id == 2  # unchanged (not in map)

    def test_drop_label(self):
        a = _ann(0, 0, 10, 10, label_id=1, aid="a")
        b = _ann(0, 0, 10, 10, label_id=2, aid="b")
        result = remap_labels([a, b], {2: None})
        assert len(result) == 1
        assert result[0].ann_id == "a"

    def test_empty_map_noop(self):
        a = _ann(0, 0, 10, 10, label_id=1, aid="a")
        result = remap_labels([a], {})
        assert len(result) == 1
        assert result[0].label_id == 1


class TestClipAndFilter:
    def test_clip_then_filter_removes_collapsed(self):
        """A bbox fully outside the image → clip → area 0 → filtered out."""
        inside = _ann(10, 10, 50, 50, aid="in")
        outside = _ann(200, 200, 300, 300, aid="out")
        result = clip_and_filter([inside, outside], img_w=100, img_h=100, min_area=1)
        assert len(result) == 1
        assert result[0].ann_id == "in"

    def test_partial_clip_survives(self):
        """A bbox partially outside → clipped → still has area."""
        a = _ann(80, 80, 120, 120, aid="partial")
        result = clip_and_filter([a], img_w=100, img_h=100, min_area=1)
        assert len(result) == 1
        assert result[0].data["x_max"] == 100.0
        assert result[0].data["y_max"] == 100.0
        assert bbox_area(result[0].data) == 400.0  # 20x20
