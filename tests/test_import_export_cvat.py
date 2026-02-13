"""Integration tests for CVAT XML import & export (Gate 5)."""

from __future__ import annotations

import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from ds_tool.infra.db import DatasetDB
from ds_tool.infra.formats.cvat_xml import export_cvat_xml, import_cvat_xml

ASSETS = Path(__file__).parent / "assets"
TINY_CVAT = ASSETS / "tiny_cvat.xml"


class TestCvatImport:
    def test_import_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            with DatasetDB(db_path) as db:
                stats = import_cvat_xml(TINY_CVAT, db)

                assert stats["labels"] == 2
                assert stats["images"] == 3
                assert stats["annotations"] == 5
                assert stats["skipped"] == 0

                assert db.image_count() == 3
                assert db.annotation_count() == 5

    def test_import_image_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            with DatasetDB(db_path) as db:
                import_cvat_xml(TINY_CVAT, db)

                img = db.get_image("img_001")
                assert img is not None
                assert img.file_path == "img_001.jpg"
                assert img.width == 640
                assert img.height == 480

    def test_import_bbox_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            with DatasetDB(db_path) as db:
                import_cvat_xml(TINY_CVAT, db)

                anns = db.get_annotations_for_image("img_001")
                assert len(anns) == 2

                cat_ann = next(a for a in anns if db.get_label(a.label_id).name == "cat")
                assert cat_ann.data["x_min"] == 10.0
                assert cat_ann.data["y_min"] == 20.0
                assert cat_ann.data["x_max"] == 110.0
                assert cat_ann.data["y_max"] == 100.0

    def test_import_with_image_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            with DatasetDB(db_path) as db:
                import_cvat_xml(TINY_CVAT, db, image_root="/data/images")

                img = db.get_image("img_001")
                assert img is not None
                normalized = img.file_path.replace("\\", "/")
                assert normalized.startswith("/data/images")

    def test_import_label_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            with DatasetDB(db_path) as db:
                import_cvat_xml(TINY_CVAT, db)

                labels = list(db.iter_labels())
                names = {lb.name for lb in labels}
                assert "cat" in names
                assert "dog" in names


class TestCvatExport:
    def test_export_creates_valid_xml(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            db_path = tmp_p / "test.db"
            out_path = tmp_p / "output.xml"

            with DatasetDB(db_path) as db:
                import_cvat_xml(TINY_CVAT, db)
                stats = export_cvat_xml(db, out_path)

            assert stats["labels"] == 2
            assert stats["images"] == 3
            assert stats["annotations"] == 5

            tree = ET.parse(out_path)
            root = tree.getroot()
            assert root.tag == "annotations"
            images = list(root.iter("image"))
            assert len(images) == 3

    def test_export_bbox_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            db_path = tmp_p / "test.db"
            out_path = tmp_p / "output.xml"

            with DatasetDB(db_path) as db:
                import_cvat_xml(TINY_CVAT, db)
                export_cvat_xml(db, out_path)

            tree = ET.parse(out_path)
            root = tree.getroot()
            # Find img_002 (only 1 box)
            for img_el in root.iter("image"):
                if img_el.get("name") == "img_002.jpg":
                    boxes = list(img_el.iter("box"))
                    assert len(boxes) == 1
                    assert float(boxes[0].get("xtl")) == 0.0
                    assert float(boxes[0].get("ytl")) == 0.0
                    assert float(boxes[0].get("xbr")) == 300.0
                    assert float(boxes[0].get("ybr")) == 250.0
                    break


class TestCvatRoundTrip:
    def test_import_export_reimport_consistency(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            db1_path = tmp_p / "db1.db"
            db2_path = tmp_p / "db2.db"
            exported = tmp_p / "exported.xml"

            with DatasetDB(db1_path) as db1:
                import_cvat_xml(TINY_CVAT, db1)
                export_cvat_xml(db1, exported)
                img_count_1 = db1.image_count()
                ann_count_1 = db1.annotation_count()
                anns_db1 = db1.get_annotations_for_image("img_001")

            with DatasetDB(db2_path) as db2:
                import_cvat_xml(exported, db2)
                assert db2.image_count() == img_count_1
                assert db2.annotation_count() == ann_count_1

                anns_db2 = db2.get_annotations_for_image("img_001")
                assert len(anns_db2) == len(anns_db1)

                for a_orig in anns_db1:
                    a_new = next(a for a in anns_db2 if a.label_id == a_orig.label_id)
                    for key in ("x_min", "y_min", "x_max", "y_max"):
                        assert abs(a_new.data[key] - a_orig.data[key]) < 0.1
