"""Pascal VOC format — import & export (bbox only).

VOC structure:
  annotations_dir/
  ├── img_001.xml
  ├── img_002.xml
  └── ...

Each XML:
  <annotation>
    <filename>img_001.jpg</filename>
    <size><width>640</width><height>480</height><depth>3</depth></size>
    <object>
      <name>cat</name>
      <bndbox><xmin>10</xmin><ymin>20</ymin><xmax>110</xmax><ymax>100</ymax></bndbox>
    </object>
  </annotation>
"""

from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from pathlib import Path

from ds_tool.domain.models import AnnotationRecord, ImageRecord, LabelRecord
from ds_tool.infra.db import DatasetDB

logger = logging.getLogger(__name__)

BATCH_SIZE = 500


# ---------------------------------------------------------------------------
# Import
# ---------------------------------------------------------------------------


def import_voc(
    annotations_dir: str | Path,
    db: DatasetDB,
    image_root: str | Path | None = None,
) -> dict[str, int]:
    """Import Pascal VOC XML annotations into *db*.

    Each XML is parsed with iterparse (streaming, memory-safe).
    Label names are assigned label_ids on first encounter (0-indexed).

    Args:
        annotations_dir: Directory containing .xml annotation files.
        db: An already-open DatasetDB.
        image_root: Optional root dir to prepend to filename.

    Returns:
        dict with counts: {"images": N, "labels": N, "annotations": N, "skipped": N}
    """
    annotations_dir = Path(annotations_dir)
    image_root = Path(image_root) if image_root else None

    stats: dict[str, int] = {"images": 0, "labels": 0, "annotations": 0, "skipped": 0}
    label_map: dict[str, int] = {}  # name → label_id
    ann_counter = 0

    xml_files = sorted(annotations_dir.glob("*.xml"))

    db.begin_batch()
    batch_n = 0

    for xml_path in xml_files:
        try:
            tree = ET.parse(xml_path)  # noqa: S314
        except ET.ParseError:
            stats["skipped"] += 1
            logger.warning("SKIP malformed XML: %s", xml_path.name)
            continue

        root = tree.getroot()

        # --- image info ---
        filename_el = root.find("filename")
        size_el = root.find("size")
        if filename_el is None or size_el is None:
            stats["skipped"] += 1
            continue

        filename = filename_el.text or ""
        width = int(size_el.findtext("width", "0"))
        height = int(size_el.findtext("height", "0"))

        if not filename or width <= 0 or height <= 0:
            stats["skipped"] += 1
            continue

        image_id = Path(filename).stem
        fp = str(image_root / filename) if image_root else filename
        db.insert_image_raw(
            ImageRecord(image_id=image_id, file_path=fp, width=width, height=height)
        )
        stats["images"] += 1
        batch_n += 1

        # --- objects ---
        for obj in root.iter("object"):
            name_el = obj.find("name")
            bndbox = obj.find("bndbox")
            if name_el is None or bndbox is None:
                stats["skipped"] += 1
                continue

            name = (name_el.text or "").strip()
            if not name:
                stats["skipped"] += 1
                continue

            # Auto-assign label_id
            if name not in label_map:
                label_id = len(label_map)
                label_map[name] = label_id
                db.insert_label_raw(LabelRecord(label_id=label_id, name=name))
                stats["labels"] += 1

            xmin = float(bndbox.findtext("xmin", "0"))
            ymin = float(bndbox.findtext("ymin", "0"))
            xmax = float(bndbox.findtext("xmax", "0"))
            ymax = float(bndbox.findtext("ymax", "0"))

            ann_counter += 1
            db.insert_annotation_raw(
                AnnotationRecord(
                    ann_id=str(ann_counter),
                    image_id=image_id,
                    ann_type="bbox",
                    label_id=label_map[name],
                    data={"x_min": xmin, "y_min": ymin, "x_max": xmax, "y_max": ymax},
                )
            )
            stats["annotations"] += 1
            batch_n += 1

        if batch_n >= BATCH_SIZE:
            db.end_batch()
            db.begin_batch()
            batch_n = 0

        # Clear parsed tree to keep memory low
        root.clear()

    db.end_batch()
    logger.info(
        "VOC import: images=%d, labels=%d, anns=%d, skipped=%d",
        stats["images"],
        stats["labels"],
        stats["annotations"],
        stats["skipped"],
    )
    return stats


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------


def export_voc(
    db: DatasetDB,
    output_dir: str | Path,
) -> dict[str, int]:
    """Export *db* to Pascal VOC XML files under *output_dir*.

    Creates one XML per image.

    Returns:
        dict with counts: {"images": N, "labels": N, "annotations": N}
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    stats: dict[str, int] = {"images": 0, "labels": 0, "annotations": 0}

    # Build label_id → name map
    id_to_name: dict[int, str] = {}
    for label in db.iter_labels():
        id_to_name[label.label_id] = label.name
        stats["labels"] += 1

    for img in db.iter_images():
        stats["images"] += 1
        anns = db.get_annotations_for_image(img.image_id)

        root = ET.Element("annotation")
        ET.SubElement(root, "filename").text = Path(img.file_path).name
        size_el = ET.SubElement(root, "size")
        ET.SubElement(size_el, "width").text = str(img.width)
        ET.SubElement(size_el, "height").text = str(img.height)
        ET.SubElement(size_el, "depth").text = "3"

        for ann in anns:
            if ann.ann_type != "bbox":
                continue
            d = ann.data
            obj = ET.SubElement(root, "object")
            ET.SubElement(obj, "name").text = id_to_name.get(ann.label_id, str(ann.label_id))
            bndbox = ET.SubElement(obj, "bndbox")
            ET.SubElement(bndbox, "xmin").text = str(int(round(d["x_min"])))
            ET.SubElement(bndbox, "ymin").text = str(int(round(d["y_min"])))
            ET.SubElement(bndbox, "xmax").text = str(int(round(d["x_max"])))
            ET.SubElement(bndbox, "ymax").text = str(int(round(d["y_max"])))
            stats["annotations"] += 1

        tree = ET.ElementTree(root)
        stem = Path(img.file_path).stem
        xml_path = output_dir / f"{stem}.xml"
        ET.indent(tree, space="  ")
        tree.write(xml_path, encoding="unicode", xml_declaration=False)

    logger.info(
        "VOC export → %s  (labels=%d, imgs=%d, anns=%d)",
        output_dir,
        stats["labels"],
        stats["images"],
        stats["annotations"],
    )
    return stats
