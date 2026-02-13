"""Tests for infra.db — SQLite schema + CRUD."""

from __future__ import annotations

import tempfile
from pathlib import Path

from ds_tool.domain.models import AnnotationRecord, ImageRecord, LabelRecord
from ds_tool.infra.db import DatasetDB


def _tmp_db() -> Path:
    return Path(tempfile.mktemp(suffix=".db"))


class TestDatasetDB:
    def test_open_creates_tables(self):
        db_path = _tmp_db()
        try:
            with DatasetDB(db_path) as db:
                tables = {
                    r[0]
                    for r in db.conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    ).fetchall()
                }
                assert "images" in tables
                assert "labels" in tables
                assert "annotations" in tables
        finally:
            db_path.unlink(missing_ok=True)

    def test_insert_and_get_label(self):
        db_path = _tmp_db()
        try:
            with DatasetDB(db_path) as db:
                lbl = LabelRecord(label_id=1, name="car", color="#ff0000")
                db.insert_label(lbl)
                got = db.get_label(1)
                assert got is not None
                assert got.name == "car"
                assert got.color == "#ff0000"
                assert db.get_label(999) is None
        finally:
            db_path.unlink(missing_ok=True)

    def test_insert_and_get_image(self):
        db_path = _tmp_db()
        try:
            with DatasetDB(db_path) as db:
                img = ImageRecord(
                    image_id="img_001",
                    file_path="/data/001.jpg",
                    width=640,
                    height=480,
                )
                db.insert_image(img)
                got = db.get_image("img_001")
                assert got is not None
                assert got.width == 640
                assert got.height == 480
                assert db.image_count() == 1
        finally:
            db_path.unlink(missing_ok=True)

    def test_iter_images_streams(self):
        db_path = _tmp_db()
        try:
            with DatasetDB(db_path) as db:
                for i in range(5):
                    db.insert_image(
                        ImageRecord(
                            image_id=f"img_{i}",
                            file_path=f"/data/{i}.jpg",
                            width=100,
                            height=100,
                        )
                    )
                ids = [img.image_id for img in db.iter_images()]
                assert len(ids) == 5
        finally:
            db_path.unlink(missing_ok=True)

    def test_insert_and_get_annotations(self):
        db_path = _tmp_db()
        try:
            with DatasetDB(db_path) as db:
                db.insert_label(LabelRecord(label_id=0, name="person"))
                db.insert_image(
                    ImageRecord(image_id="img_0", file_path="/data/0.jpg", width=640, height=480)
                )
                ann = AnnotationRecord(
                    ann_id="ann_0",
                    image_id="img_0",
                    ann_type="bbox",
                    label_id=0,
                    data={"x_min": 10.0, "y_min": 20.0, "x_max": 100.0, "y_max": 200.0},
                )
                db.insert_annotation(ann)

                anns = db.get_annotations_for_image("img_0")
                assert len(anns) == 1
                assert anns[0].data["x_min"] == 10.0
                assert db.annotation_count() == 1

                # no annotations for unknown image
                assert db.get_annotations_for_image("unknown") == []
        finally:
            db_path.unlink(missing_ok=True)

    def test_batch_insert_annotations(self):
        db_path = _tmp_db()
        try:
            with DatasetDB(db_path) as db:
                db.insert_label(LabelRecord(label_id=0, name="cat"))
                db.insert_image(
                    ImageRecord(image_id="img_0", file_path="/data/0.jpg", width=100, height=100)
                )
                batch = [
                    AnnotationRecord(
                        ann_id=f"ann_{i}",
                        image_id="img_0",
                        ann_type="bbox",
                        label_id=0,
                        data={"x_min": float(i), "y_min": 0, "x_max": float(i + 10), "y_max": 10},
                    )
                    for i in range(20)
                ]
                db.insert_annotations_batch(batch)
                assert db.annotation_count() == 20
        finally:
            db_path.unlink(missing_ok=True)
