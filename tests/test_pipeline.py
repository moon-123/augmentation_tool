"""Smoke test for the dummy pipeline (Gate 1).

Creates a tiny 8x8 image, registers it in SQLite, runs the pipeline,
and verifies the output file exists.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import cv2
import numpy as np
from ds_tool.app.run_pipeline import run_pipeline
from ds_tool.domain.models import AnnotationRecord, ImageRecord, LabelRecord
from ds_tool.infra.db import DatasetDB


def test_dummy_pipeline_copies_one_image():
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        input_dir = tmp / "input"
        output_dir = tmp / "output"
        input_dir.mkdir()

        # Create a tiny test image (8x8 blue)
        img = np.zeros((8, 8, 3), dtype=np.uint8)
        img[:, :] = (255, 0, 0)  # BGR blue
        img_path = input_dir / "sample.png"
        cv2.imwrite(str(img_path), img)

        db_path = tmp / "test.db"
        with DatasetDB(db_path) as db:
            # Register label + image + annotation
            db.insert_label(LabelRecord(label_id=0, name="obj"))
            db.insert_image(
                ImageRecord(
                    image_id="sample",
                    file_path=str(img_path),
                    width=8,
                    height=8,
                )
            )
            db.insert_annotation(
                AnnotationRecord(
                    ann_id="a0",
                    image_id="sample",
                    ann_type="bbox",
                    label_id=0,
                    data={"x_min": 1, "y_min": 1, "x_max": 6, "y_max": 6},
                )
            )

            result = run_pipeline(db, output_dir)

        assert result.processed == 1
        assert result.skipped == 0
        assert len(result.errors) == 0

        # Output file should exist and be readable
        out_file = output_dir / "sample.png"
        assert out_file.exists()
        loaded = cv2.imread(str(out_file))
        assert loaded is not None
        assert loaded.shape == (8, 8, 3)
