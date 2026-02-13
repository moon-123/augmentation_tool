"""Tests for Ultralytics YOLO Segmentation 1.0 import & export."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import yaml
from ds_tool.domain.augmentations import apply_flip_h
from ds_tool.infra.db import DatasetDB
from ds_tool.infra.formats.yolo_seg import export_yolo_seg, import_yolo_seg

# ---------------------------------------------------------------------------
# Fixture helper — build a tiny YOLO Seg dataset in tmp_path
# ---------------------------------------------------------------------------

def _make_dataset(tmp_path: Path) -> Path:
    """Create a minimal Ultralytics YOLO Seg dataset and return its root."""
    root = tmp_path / "dataset"
    img_dir = root / "images" / "train"
    lbl_dir = root / "labels" / "train"
    img_dir.mkdir(parents=True)
    lbl_dir.mkdir(parents=True)

    # data.yaml
    yaml_data = {"names": {0: "cat", 1: "dog"}, "path": ".", "train": "images/train"}
    with open(root / "data.yaml", "w") as f:
        yaml.dump(yaml_data, f)

    # 100x100 solid blue image
    img = np.full((100, 100, 3), (255, 0, 0), dtype=np.uint8)
    cv2.imwrite(str(img_dir / "img001.png"), img)

    # Label file with 2 polygons (normalised coords)
    # Polygon 1 (cat): triangle (0.1,0.1) (0.5,0.1) (0.3,0.5)
    # Polygon 2 (dog): quad (0.6,0.6) (0.9,0.6) (0.9,0.9) (0.6,0.9)
    lines = [
        "0 0.1 0.1 0.5 0.1 0.3 0.5",
        "1 0.6 0.6 0.9 0.6 0.9 0.9 0.6 0.9",
    ]
    (lbl_dir / "img001.txt").write_text("\n".join(lines) + "\n")

    return root


# ===================================================================
# Import tests
# ===================================================================


class TestYoloSegImport:
    def test_import_counts(self, tmp_path):
        root = _make_dataset(tmp_path)
        db = DatasetDB(tmp_path / "test.db")
        db.open()
        stats = import_yolo_seg(root, db)
        assert stats["images"] == 1
        assert stats["labels"] == 2
        assert stats["annotations"] == 2
        assert stats["skipped"] == 0
        db.close()

    def test_import_polygon_pixel_coords(self, tmp_path):
        root = _make_dataset(tmp_path)
        db = DatasetDB(tmp_path / "test.db")
        db.open()
        import_yolo_seg(root, db)

        anns = db.get_annotations_for_image("img001")
        # Find cat polygon (label_id=0)
        cat = [a for a in anns if a.label_id == 0]
        assert len(cat) == 1
        pts = cat[0].data["points"]
        # 100x100 image: (0.1*100, 0.1*100) = (10, 10)
        assert abs(pts[0][0] - 10.0) < 1e-6
        assert abs(pts[0][1] - 10.0) < 1e-6
        # (0.5*100, 0.1*100) = (50, 10)
        assert abs(pts[1][0] - 50.0) < 1e-6
        assert abs(pts[1][1] - 10.0) < 1e-6
        db.close()

    def test_import_polygon_min_points(self, tmp_path):
        """Lines with fewer than 3 points should be skipped."""
        root = _make_dataset(tmp_path)
        # Add a bad line with only 2 points (5 tokens)
        lbl = root / "labels" / "train" / "img001.txt"
        content = lbl.read_text()
        content += "0 0.1 0.1 0.2 0.2\n"  # only 2 points
        lbl.write_text(content)

        db = DatasetDB(tmp_path / "test.db")
        db.open()
        stats = import_yolo_seg(root, db)
        assert stats["annotations"] == 2  # original 2 only
        assert stats["skipped"] == 1
        db.close()

    def test_import_names_list_format(self, tmp_path):
        """data.yaml with names as list instead of dict."""
        root = _make_dataset(tmp_path)
        # Rewrite data.yaml with list format
        yaml_data = {"names": ["cat", "dog"], "path": ".", "train": "images/train"}
        with open(root / "data.yaml", "w") as f:
            yaml.dump(yaml_data, f)

        db = DatasetDB(tmp_path / "test.db")
        db.open()
        stats = import_yolo_seg(root, db)
        assert stats["labels"] == 2

        labels = list(db.iter_labels())
        names = {lb.name for lb in labels}
        assert "cat" in names
        assert "dog" in names
        db.close()

    def test_import_all_ann_types_polygon(self, tmp_path):
        """All imported annotations should be polygon type."""
        root = _make_dataset(tmp_path)
        db = DatasetDB(tmp_path / "test.db")
        db.open()
        import_yolo_seg(root, db)

        anns = db.get_annotations_for_image("img001")
        for ann in anns:
            assert ann.ann_type == "polygon"
        db.close()


# ===================================================================
# Export tests
# ===================================================================


class TestYoloSegExport:
    def test_export_creates_valid_structure(self, tmp_path):
        root = _make_dataset(tmp_path)
        db = DatasetDB(tmp_path / "test.db")
        db.open()
        import_yolo_seg(root, db)

        out = tmp_path / "export"
        export_yolo_seg(db, out)

        assert (out / "data.yaml").exists()
        assert (out / "labels" / "train").is_dir()
        assert (out / "labels" / "train" / "img001.txt").exists()
        db.close()

    def test_export_normalized_coords(self, tmp_path):
        root = _make_dataset(tmp_path)
        db = DatasetDB(tmp_path / "test.db")
        db.open()
        import_yolo_seg(root, db)

        out = tmp_path / "export"
        export_yolo_seg(db, out)

        content = (out / "labels" / "train" / "img001.txt").read_text()
        lines = [ln for ln in content.strip().split("\n") if ln.strip()]
        assert len(lines) == 2

        # Parse first line (cat triangle)
        parts = lines[0].split()
        coords = [float(x) for x in parts[1:]]
        # All coords should be in [0, 1]
        assert all(0.0 <= c <= 1.0 for c in coords)
        # 6 decimal precision
        assert "." in parts[1]
        decimal_part = parts[1].split(".")[1]
        assert len(decimal_part) == 6
        db.close()

    def test_export_data_yaml_names(self, tmp_path):
        root = _make_dataset(tmp_path)
        db = DatasetDB(tmp_path / "test.db")
        db.open()
        import_yolo_seg(root, db)

        out = tmp_path / "export"
        export_yolo_seg(db, out)

        with open(out / "data.yaml") as f:
            data = yaml.safe_load(f)
        assert 0 in data["names"]
        assert data["names"][0] == "cat"
        assert data["names"][1] == "dog"
        db.close()

    def test_export_clips_out_of_range(self, tmp_path):
        """Polygon coords outside [0,1] should be clipped."""
        root = _make_dataset(tmp_path)
        # Overwrite label with out-of-range coords
        lbl = root / "labels" / "train" / "img001.txt"
        # Polygon with coords > 1.0
        lbl.write_text("0 -0.1 0.1 1.2 0.1 0.5 1.3\n")

        db = DatasetDB(tmp_path / "test.db")
        db.open()
        import_yolo_seg(root, db)

        out = tmp_path / "export"
        stats = export_yolo_seg(db, out)

        content = (out / "labels" / "train" / "img001.txt").read_text()
        parts = content.strip().split()
        coords = [float(x) for x in parts[1:]]
        # All coords should now be clipped to [0, 1]
        assert all(0.0 <= c <= 1.0 for c in coords)
        assert stats["clipped"] >= 1
        db.close()


# ===================================================================
# Round-trip test
# ===================================================================


class TestYoloSegRoundTrip:
    def test_import_export_reimport_consistency(self, tmp_path):
        root = _make_dataset(tmp_path)

        # First import
        db1 = DatasetDB(tmp_path / "db1.db")
        db1.open()
        import_yolo_seg(root, db1)
        anns1 = db1.get_annotations_for_image("img001")

        # Export
        out = tmp_path / "export"
        export_yolo_seg(db1, out)
        db1.close()

        # Make images dir for re-import (exporter doesn't copy images)
        img_out = out / "images" / "train"
        img_out.mkdir(parents=True, exist_ok=True)
        import shutil
        shutil.copy(root / "images" / "train" / "img001.png", img_out / "img001.png")

        # Re-import
        db2 = DatasetDB(tmp_path / "db2.db")
        db2.open()
        import_yolo_seg(out, db2)
        anns2 = db2.get_annotations_for_image("img001")
        db2.close()

        assert len(anns1) == len(anns2)
        for a1, a2 in zip(
            sorted(anns1, key=lambda a: a.label_id),
            sorted(anns2, key=lambda a: a.label_id),
        ):
            assert a1.ann_type == a2.ann_type == "polygon"
            assert a1.label_id == a2.label_id
            pts1 = a1.data["points"]
            pts2 = a2.data["points"]
            assert len(pts1) == len(pts2)
            for p1, p2 in zip(pts1, pts2):
                assert abs(p1[0] - p2[0]) < 0.5  # normalized→pixel rounding
                assert abs(p1[1] - p2[1]) < 0.5


# ===================================================================
# Augmentation compatibility test
# ===================================================================


class TestYoloSegAugmentation:
    def test_flip_h_transforms_polygon(self, tmp_path):
        """Flip H should mirror polygon x-coords."""
        root = _make_dataset(tmp_path)
        db = DatasetDB(tmp_path / "test.db")
        db.open()
        import_yolo_seg(root, db)

        img = np.full((100, 100, 3), 128, dtype=np.uint8)
        anns = db.get_annotations_for_image("img001")

        # Find cat polygon
        cat = [a for a in anns if a.label_id == 0][0]
        orig_pts = cat.data["points"]

        # Flip
        flipped_img, flipped_anns = apply_flip_h(img, anns)
        flipped_cat = [a for a in flipped_anns if a.label_id == 0][0]
        flip_pts = flipped_cat.data["points"]

        # x coords should be mirrored: new_x = width - old_x = 100 - old_x
        for orig, flipped in zip(orig_pts, flip_pts):
            assert abs(flipped[0] - (100.0 - orig[0])) < 1e-4
            assert abs(flipped[1] - orig[1]) < 1e-4  # y unchanged

        db.close()
