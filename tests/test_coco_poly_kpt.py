"""Tests for COCO polygon + keypoints import/export (Gate 5)."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from ds_tool.infra.db import DatasetDB
from ds_tool.infra.formats.coco import export_coco, import_coco_streaming

ASSETS = Path(__file__).parent / "assets"
TINY_PKT = ASSETS / "tiny_coco_poly_kpt.json"


class TestCocoPolygonImport:
    def test_import_creates_polygon_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            with DatasetDB(db_path) as db:
                stats = import_coco_streaming(TINY_PKT, db)

                # 1 bbox + 1 polygon + 1 keypoints = 3 annotations
                assert stats["annotations"] == 3

                anns = db.get_annotations_for_image("1")
                types = {a.ann_type for a in anns}
                assert "bbox" in types
                assert "polygon" in types
                assert "keypoints" in types

    def test_polygon_points(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            with DatasetDB(db_path) as db:
                import_coco_streaming(TINY_PKT, db)

                anns = db.get_annotations_for_image("1")
                poly = next(a for a in anns if a.ann_type == "polygon")
                points = poly.data["points"]
                assert len(points) == 4
                assert points[0] == [10.0, 20.0]
                assert points[2] == [110.0, 100.0]

    def test_keypoints_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            with DatasetDB(db_path) as db:
                import_coco_streaming(TINY_PKT, db)

                anns = db.get_annotations_for_image("1")
                kpt = next(a for a in anns if a.ann_type == "keypoints")
                assert kpt.data["num_keypoints"] == 3
                assert len(kpt.data["keypoints"]) == 9
                assert kpt.data["keypoints"][:3] == [50.0, 30.0, 2.0]


class TestCocoPolygonExport:
    def test_export_merges_polygon_and_keypoints(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            db_path = tmp_p / "test.db"
            out_path = tmp_p / "output.json"

            with DatasetDB(db_path) as db:
                import_coco_streaming(TINY_PKT, db)
                stats = export_coco(db, out_path)

            # Should merge into 1 COCO annotation
            assert stats["annotations"] == 1

            with open(out_path, encoding="utf-8") as f:
                data = json.load(f)

            assert len(data["annotations"]) == 1
            ann = data["annotations"][0]
            assert "bbox" in ann
            assert "segmentation" in ann
            assert "keypoints" in ann
            assert "num_keypoints" in ann

            # Verify polygon data
            seg = ann["segmentation"]
            assert len(seg) == 1  # one polygon
            assert len(seg[0]) == 8  # 4 points × 2 coords

            # Verify keypoints data
            assert len(ann["keypoints"]) == 9
            assert ann["num_keypoints"] == 3


class TestCocoPolygonRoundTrip:
    def test_round_trip_preserves_all_types(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            db1_path = tmp_p / "db1.db"
            db2_path = tmp_p / "db2.db"
            exported = tmp_p / "exported.json"

            with DatasetDB(db1_path) as db1:
                import_coco_streaming(TINY_PKT, db1)
                export_coco(db1, exported)

                anns1 = db1.get_annotations_for_image("1")
                poly1 = next(a for a in anns1 if a.ann_type == "polygon")
                kpt1 = next(a for a in anns1 if a.ann_type == "keypoints")

            with DatasetDB(db2_path) as db2:
                import_coco_streaming(exported, db2)

                anns2 = db2.get_annotations_for_image("1")
                types = {a.ann_type for a in anns2}
                assert "bbox" in types
                assert "polygon" in types
                assert "keypoints" in types

                poly2 = next(a for a in anns2 if a.ann_type == "polygon")
                kpt2 = next(a for a in anns2 if a.ann_type == "keypoints")

                # Polygon points preserved
                for p1, p2 in zip(poly1.data["points"], poly2.data["points"]):
                    assert abs(p1[0] - p2[0]) < 1e-6
                    assert abs(p1[1] - p2[1]) < 1e-6

                # Keypoints preserved
                for v1, v2 in zip(
                    kpt1.data["keypoints"], kpt2.data["keypoints"]
                ):
                    assert abs(v1 - v2) < 1e-6
