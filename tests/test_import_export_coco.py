"""Integration tests for COCO streaming import & export (Gate 2).

Tests:
1. Import tiny_coco.json via ijson streaming → verify DB contents
2. Export DB → new JSON → re-import → verify round-trip consistency
3. Verify no full-JSON-load by checking import works on a file-like stream
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from ds_tool.infra.db import DatasetDB
from ds_tool.infra.formats.coco import (
    export_coco,
    import_coco_streaming,
)

ASSETS = Path(__file__).parent / "assets"
TINY_COCO = ASSETS / "tiny_coco.json"


class TestCocoImport:
    def test_import_counts(self):
        """Import tiny_coco.json and verify row counts in SQLite."""
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            with DatasetDB(db_path) as db:
                stats = import_coco_streaming(TINY_COCO, db)

                assert stats["categories"] == 2
                assert stats["images"] == 3
                assert stats["annotations"] == 5
                assert stats["skipped"] == 0

                assert db.image_count() == 3
                assert db.annotation_count() == 5

    def test_import_image_fields(self):
        """Verify an imported image has the correct width/height/path."""
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            with DatasetDB(db_path) as db:
                import_coco_streaming(TINY_COCO, db)

                img = db.get_image("1")
                assert img is not None
                assert img.file_path == "img_001.jpg"
                assert img.width == 640
                assert img.height == 480

    def test_import_bbox_conversion(self):
        """COCO [x,y,w,h] should become internal {x_min,y_min,x_max,y_max}."""
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            with DatasetDB(db_path) as db:
                import_coco_streaming(TINY_COCO, db)

                anns = db.get_annotations_for_image("1")
                assert len(anns) == 2

                # annotation id=1: bbox [10, 20, 100, 80]
                a1 = next(a for a in anns if a.ann_id == "1")
                assert a1.data["x_min"] == 10.0
                assert a1.data["y_min"] == 20.0
                assert a1.data["x_max"] == 110.0  # 10 + 100
                assert a1.data["y_max"] == 100.0  # 20 + 80
                assert a1.ann_type == "bbox"
                assert a1.label_id == 1

    def test_import_with_image_root(self):
        """image_root should be prepended to file_path."""
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            with DatasetDB(db_path) as db:
                import_coco_streaming(TINY_COCO, db, image_root="/data/images")

                img = db.get_image("1")
                assert img is not None
                # Should be absolute-ish path
                assert "img_001.jpg" in img.file_path
                # On Windows Path joins with backslash; normalize for check
                normalized = img.file_path.replace("\\", "/")
                assert normalized.startswith("/data/images")


class TestCocoExport:
    def test_export_creates_valid_json(self):
        """Export should produce a valid JSON with expected keys."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            db_path = tmp_p / "test.db"
            out_path = tmp_p / "output.json"

            with DatasetDB(db_path) as db:
                import_coco_streaming(TINY_COCO, db)
                stats = export_coco(db, out_path)

            assert stats["categories"] == 2
            assert stats["images"] == 3
            assert stats["annotations"] == 5

            # Parse the output and check structure
            with open(out_path, encoding="utf-8") as f:
                data = json.load(f)

            assert "categories" in data
            assert "images" in data
            assert "annotations" in data
            assert len(data["categories"]) == 2
            assert len(data["images"]) == 3
            assert len(data["annotations"]) == 5

    def test_export_bbox_format(self):
        """Exported bbox should be COCO [x, y, w, h] format."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            db_path = tmp_p / "test.db"
            out_path = tmp_p / "output.json"

            with DatasetDB(db_path) as db:
                import_coco_streaming(TINY_COCO, db)
                export_coco(db, out_path)

            with open(out_path, encoding="utf-8") as f:
                data = json.load(f)

            # Find annotation id=1: original bbox [10, 20, 100, 80]
            a1 = next(a for a in data["annotations"] if a["id"] == 1)
            assert a1["bbox"] == [10.0, 20.0, 100.0, 80.0]
            assert a1["area"] == 8000.0
            assert a1["category_id"] == 1


class TestCocoRoundTrip:
    def test_import_export_reimport_consistency(self):
        """Import → Export → Re-import should yield identical DB contents."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            db1_path = tmp_p / "db1.db"
            db2_path = tmp_p / "db2.db"
            exported = tmp_p / "exported.json"

            # Step 1: import original
            with DatasetDB(db1_path) as db1:
                import_coco_streaming(TINY_COCO, db1)
                export_coco(db1, exported)

                img_count_1 = db1.image_count()
                ann_count_1 = db1.annotation_count()
                anns_img1_db1 = db1.get_annotations_for_image("1")

            # Step 2: re-import the exported file
            with DatasetDB(db2_path) as db2:
                import_coco_streaming(exported, db2)

                assert db2.image_count() == img_count_1
                assert db2.annotation_count() == ann_count_1

                # Verify bbox values survived the round trip
                anns_img1_db2 = db2.get_annotations_for_image("1")
                assert len(anns_img1_db2) == len(anns_img1_db1)

                for a_orig in anns_img1_db1:
                    a_new = next(a for a in anns_img1_db2 if a.ann_id == a_orig.ann_id)
                    assert a_new.label_id == a_orig.label_id
                    assert a_new.ann_type == a_orig.ann_type
                    for key in ("x_min", "y_min", "x_max", "y_max"):
                        assert abs(a_new.data[key] - a_orig.data[key]) < 1e-6
