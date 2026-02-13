"""Integration tests for VOC import & export (Gate 5)."""

from __future__ import annotations

import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from ds_tool.infra.db import DatasetDB
from ds_tool.infra.formats.voc import export_voc, import_voc

ASSETS = Path(__file__).parent / "assets"
TINY_VOC = ASSETS / "tiny_voc"


class TestVocImport:
    def test_import_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            with DatasetDB(db_path) as db:
                stats = import_voc(TINY_VOC, db)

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
                import_voc(TINY_VOC, db)

                img = db.get_image("img_001")
                assert img is not None
                assert img.file_path == "img_001.jpg"
                assert img.width == 640
                assert img.height == 480

    def test_import_bbox_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            with DatasetDB(db_path) as db:
                import_voc(TINY_VOC, db)

                anns = db.get_annotations_for_image("img_001")
                assert len(anns) == 2

                # Find cat bbox (first object in XML)
                cat_ann = next(a for a in anns if db.get_label(a.label_id).name == "cat")
                assert cat_ann.data["x_min"] == 10.0
                assert cat_ann.data["y_min"] == 20.0
                assert cat_ann.data["x_max"] == 110.0
                assert cat_ann.data["y_max"] == 100.0

    def test_import_with_image_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            with DatasetDB(db_path) as db:
                import_voc(TINY_VOC, db, image_root="/data/images")

                img = db.get_image("img_001")
                assert img is not None
                normalized = img.file_path.replace("\\", "/")
                assert normalized.startswith("/data/images")
                assert "img_001.jpg" in normalized

    def test_import_label_automap(self):
        """Labels should be auto-assigned 0-indexed IDs on first encounter."""
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            with DatasetDB(db_path) as db:
                import_voc(TINY_VOC, db)

                labels = list(db.iter_labels())
                names = {lb.name for lb in labels}
                assert "cat" in names
                assert "dog" in names


class TestVocExport:
    def test_export_creates_valid_xml(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            db_path = tmp_p / "test.db"
            out_dir = tmp_p / "export"

            with DatasetDB(db_path) as db:
                import_voc(TINY_VOC, db)
                stats = export_voc(db, out_dir)

            assert stats["labels"] == 2
            assert stats["images"] == 3
            assert stats["annotations"] == 5

            xml_path = out_dir / "img_001.xml"
            assert xml_path.exists()
            tree = ET.parse(xml_path)
            root = tree.getroot()
            assert root.findtext("filename") == "img_001.jpg"
            assert root.findtext("size/width") == "640"
            objects = list(root.iter("object"))
            assert len(objects) == 2

    def test_export_bbox_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            db_path = tmp_p / "test.db"
            out_dir = tmp_p / "export"

            with DatasetDB(db_path) as db:
                import_voc(TINY_VOC, db)
                export_voc(db, out_dir)

            tree = ET.parse(out_dir / "img_002.xml")
            obj = list(tree.getroot().iter("object"))[0]
            bndbox = obj.find("bndbox")
            assert bndbox.findtext("xmin") == "0"
            assert bndbox.findtext("ymin") == "0"
            assert bndbox.findtext("xmax") == "300"
            assert bndbox.findtext("ymax") == "250"


class TestVocRoundTrip:
    def test_import_export_reimport_consistency(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            db1_path = tmp_p / "db1.db"
            db2_path = tmp_p / "db2.db"
            export_dir = tmp_p / "exported"

            with DatasetDB(db1_path) as db1:
                import_voc(TINY_VOC, db1)
                export_voc(db1, export_dir)
                img_count_1 = db1.image_count()
                ann_count_1 = db1.annotation_count()
                anns_db1 = db1.get_annotations_for_image("img_001")

            with DatasetDB(db2_path) as db2:
                import_voc(export_dir, db2)
                assert db2.image_count() == img_count_1
                assert db2.annotation_count() == ann_count_1

                anns_db2 = db2.get_annotations_for_image("img_001")
                assert len(anns_db2) == len(anns_db1)

                for a_orig in anns_db1:
                    a_new = next(a for a in anns_db2 if a.label_id == a_orig.label_id)
                    for key in ("x_min", "y_min", "x_max", "y_max"):
                        assert abs(a_new.data[key] - a_orig.data[key]) < 1.0
