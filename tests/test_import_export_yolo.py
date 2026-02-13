"""Integration tests for YOLO import & export (Gate 5)."""

from __future__ import annotations

import tempfile
from pathlib import Path

import cv2
import numpy as np
from ds_tool.infra.db import DatasetDB
from ds_tool.infra.formats.yolo import export_yolo, import_yolo

ASSETS = Path(__file__).parent / "assets"
TINY_YOLO = ASSETS / "tiny_yolo"


def _create_dummy_images(images_dir: Path) -> None:
    """Create tiny images matching tiny_yolo dataset."""
    images_dir.mkdir(parents=True, exist_ok=True)
    for name, (w, h) in [
        ("img_001.jpg", (640, 480)),
        ("img_002.jpg", (800, 600)),
        ("img_003.jpg", (320, 240)),
    ]:
        img = np.zeros((h, w, 3), dtype=np.uint8)
        cv2.imwrite(str(images_dir / name), img)


class TestYoloImport:
    def test_import_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            images_dir = Path(tmp) / "images"
            _create_dummy_images(images_dir)

            db_path = Path(tmp) / "test.db"
            with DatasetDB(db_path) as db:
                stats = import_yolo(TINY_YOLO, db, images_dir=images_dir)

                assert stats["labels"] == 2
                assert stats["images"] == 3
                assert stats["annotations"] == 5
                assert stats["skipped"] == 0

                assert db.image_count() == 3
                assert db.annotation_count() == 5

    def test_import_bbox_denormalization(self):
        """Normalised YOLO coords should be converted to pixel coords."""
        with tempfile.TemporaryDirectory() as tmp:
            images_dir = Path(tmp) / "images"
            _create_dummy_images(images_dir)

            db_path = Path(tmp) / "test.db"
            with DatasetDB(db_path) as db:
                import_yolo(TINY_YOLO, db, images_dir=images_dir)

                # img_001 (640x480): first ann = cat, COCO bbox [10,20,100,80]
                # internal: x_min=10, y_min=20, x_max=110, y_max=100
                anns = db.get_annotations_for_image("img_001")
                assert len(anns) == 2

                # Find the cat annotation (label_id=0)
                cat_ann = next(a for a in anns if a.label_id == 0)
                assert abs(cat_ann.data["x_min"] - 10.0) < 1.0
                assert abs(cat_ann.data["y_min"] - 20.0) < 1.0
                assert abs(cat_ann.data["x_max"] - 110.0) < 1.0
                assert abs(cat_ann.data["y_max"] - 100.0) < 1.0

    def test_import_label_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            images_dir = Path(tmp) / "images"
            _create_dummy_images(images_dir)

            db_path = Path(tmp) / "test.db"
            with DatasetDB(db_path) as db:
                import_yolo(TINY_YOLO, db, images_dir=images_dir)

                cat_label = db.get_label(0)
                dog_label = db.get_label(1)
                assert cat_label is not None and cat_label.name == "cat"
                assert dog_label is not None and dog_label.name == "dog"


class TestYoloExport:
    def test_export_creates_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            images_dir = tmp_p / "images"
            _create_dummy_images(images_dir)

            db_path = tmp_p / "test.db"
            out_dir = tmp_p / "export"

            with DatasetDB(db_path) as db:
                import_yolo(TINY_YOLO, db, images_dir=images_dir)
                stats = export_yolo(db, out_dir)

            assert stats["labels"] == 2
            assert stats["images"] == 3
            assert stats["annotations"] == 5

            assert (out_dir / "classes.txt").exists()
            assert (out_dir / "labels" / "img_001.txt").exists()
            assert (out_dir / "labels" / "img_002.txt").exists()
            assert (out_dir / "labels" / "img_003.txt").exists()

    def test_export_normalized_coords(self):
        """Exported YOLO coords should be normalised 0-1."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            images_dir = tmp_p / "images"
            _create_dummy_images(images_dir)

            db_path = tmp_p / "test.db"
            out_dir = tmp_p / "export"

            with DatasetDB(db_path) as db:
                import_yolo(TINY_YOLO, db, images_dir=images_dir)
                export_yolo(db, out_dir)

            lines = (out_dir / "labels" / "img_002.txt").read_text().strip().splitlines()
            assert len(lines) == 1
            parts = lines[0].split()
            # class, cx, cy, w, h — all should be 0 < val <= 1
            for val in parts[1:]:
                assert 0.0 <= float(val) <= 1.0


class TestYoloRoundTrip:
    def test_import_export_reimport_consistency(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            images_dir = tmp_p / "images"
            _create_dummy_images(images_dir)

            db1_path = tmp_p / "db1.db"
            db2_path = tmp_p / "db2.db"
            export_dir = tmp_p / "exported"

            # Import original
            with DatasetDB(db1_path) as db1:
                import_yolo(TINY_YOLO, db1, images_dir=images_dir)
                export_yolo(db1, export_dir)
                img_count_1 = db1.image_count()
                ann_count_1 = db1.annotation_count()
                anns_db1 = db1.get_annotations_for_image("img_001")

            # Copy images to exported dir for re-import
            exp_images = export_dir / "images"
            _create_dummy_images(exp_images)

            # Re-import
            with DatasetDB(db2_path) as db2:
                import_yolo(export_dir, db2, images_dir=exp_images)
                assert db2.image_count() == img_count_1
                assert db2.annotation_count() == ann_count_1

                # Bbox values should survive round-trip (within tolerance)
                anns_db2 = db2.get_annotations_for_image("img_001")
                assert len(anns_db2) == len(anns_db1)

                for a_orig in anns_db1:
                    a_new = next(
                        a for a in anns_db2 if a.label_id == a_orig.label_id
                    )
                    for key in ("x_min", "y_min", "x_max", "y_max"):
                        assert abs(a_new.data[key] - a_orig.data[key]) < 2.0
