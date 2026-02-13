"""CVAT for Images XML format — import & export (bbox only).

CVAT XML structure:
  <annotations>
    <meta>
      <task>
        <labels>
          <label><name>cat</name></label>
          ...
        </labels>
      </task>
    </meta>
    <image id="0" name="img_001.jpg" width="640" height="480">
      <box label="cat" xtl="10.0" ytl="20.0" xbr="110.0" ybr="100.0"/>
    </image>
  </annotations>

Import uses iterparse for streaming. Export writes XML element-by-element.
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
# Import (streaming via iterparse)
# ---------------------------------------------------------------------------


def import_cvat_xml(
    xml_path: str | Path,
    db: DatasetDB,
    image_root: str | Path | None = None,
) -> dict[str, int]:
    """Stream-parse a CVAT-for-Images XML and insert records into *db*.

    Args:
        xml_path: Path to the CVAT XML file.
        db: An already-open DatasetDB.
        image_root: Optional root dir to prepend to image names.

    Returns:
        dict with counts: {"images": N, "labels": N, "annotations": N, "skipped": N}
    """
    xml_path = Path(xml_path)
    image_root = Path(image_root) if image_root else None

    stats: dict[str, int] = {"images": 0, "labels": 0, "annotations": 0, "skipped": 0}
    label_map: dict[str, int] = {}  # name → label_id
    ann_counter = 0

    # First pass: extract labels from <meta>
    tree = ET.parse(xml_path)  # noqa: S314
    root = tree.getroot()

    meta = root.find("meta")
    if meta is not None:
        task = meta.find("task")
        if task is not None:
            labels_el = task.find("labels")
            if labels_el is not None:
                db.begin_batch()
                for label_el in labels_el.iter("label"):
                    name_el = label_el.find("name")
                    if name_el is None or not name_el.text:
                        continue
                    name = name_el.text.strip()
                    if name not in label_map:
                        label_id = len(label_map)
                        label_map[name] = label_id
                        db.insert_label_raw(LabelRecord(label_id=label_id, name=name))
                        stats["labels"] += 1
                db.end_batch()

    # Second pass: images and boxes via iterparse for memory safety
    db.begin_batch()
    batch_n = 0

    for event, elem in ET.iterparse(str(xml_path), events=("end",)):
        if elem.tag != "image":
            continue

        name = elem.get("name", "")
        width = int(elem.get("width", "0"))
        height = int(elem.get("height", "0"))

        if not name or width <= 0 or height <= 0:
            stats["skipped"] += 1
            elem.clear()
            continue

        image_id = Path(name).stem
        fp = str(image_root / name) if image_root else name
        db.insert_image_raw(
            ImageRecord(image_id=image_id, file_path=fp, width=width, height=height)
        )
        stats["images"] += 1
        batch_n += 1

        # Parse <box> children
        for box in elem.iter("box"):
            label_name = box.get("label", "")
            if not label_name:
                stats["skipped"] += 1
                continue

            # Auto-assign label_id if not from meta
            if label_name not in label_map:
                label_id = len(label_map)
                label_map[label_name] = label_id
                db.insert_label_raw(LabelRecord(label_id=label_id, name=label_name))
                stats["labels"] += 1

            xtl = float(box.get("xtl", "0"))
            ytl = float(box.get("ytl", "0"))
            xbr = float(box.get("xbr", "0"))
            ybr = float(box.get("ybr", "0"))

            ann_counter += 1
            db.insert_annotation_raw(
                AnnotationRecord(
                    ann_id=str(ann_counter),
                    image_id=image_id,
                    ann_type="bbox",
                    label_id=label_map[label_name],
                    data={"x_min": xtl, "y_min": ytl, "x_max": xbr, "y_max": ybr},
                )
            )
            stats["annotations"] += 1
            batch_n += 1

        # Free processed element
        elem.clear()

        if batch_n >= BATCH_SIZE:
            db.end_batch()
            db.begin_batch()
            batch_n = 0

    db.end_batch()
    logger.info(
        "CVAT import: images=%d, labels=%d, anns=%d, skipped=%d",
        stats["images"],
        stats["labels"],
        stats["annotations"],
        stats["skipped"],
    )
    return stats


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------


def export_cvat_xml(
    db: DatasetDB,
    output_path: str | Path,
) -> dict[str, int]:
    """Export *db* to CVAT-for-Images XML.

    Returns:
        dict with counts: {"images": N, "labels": N, "annotations": N}
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    stats: dict[str, int] = {"images": 0, "labels": 0, "annotations": 0}

    root = ET.Element("annotations")

    # --- meta / labels ---
    meta = ET.SubElement(root, "meta")
    task = ET.SubElement(meta, "task")
    labels_el = ET.SubElement(task, "labels")

    id_to_name: dict[int, str] = {}
    for label in db.iter_labels():
        id_to_name[label.label_id] = label.name
        lbl = ET.SubElement(labels_el, "label")
        ET.SubElement(lbl, "name").text = label.name
        stats["labels"] += 1

    # --- images + boxes ---
    img_idx = 0
    for img in db.iter_images():
        img_el = ET.SubElement(root, "image")
        img_el.set("id", str(img_idx))
        img_el.set("name", Path(img.file_path).name)
        img_el.set("width", str(img.width))
        img_el.set("height", str(img.height))
        stats["images"] += 1
        img_idx += 1

        anns = db.get_annotations_for_image(img.image_id)
        for ann in anns:
            if ann.ann_type != "bbox":
                continue
            d = ann.data
            box = ET.SubElement(img_el, "box")
            box.set("label", id_to_name.get(ann.label_id, str(ann.label_id)))
            box.set("xtl", f"{d['x_min']:.2f}")
            box.set("ytl", f"{d['y_min']:.2f}")
            box.set("xbr", f"{d['x_max']:.2f}")
            box.set("ybr", f"{d['y_max']:.2f}")
            stats["annotations"] += 1

    tree = ET.ElementTree(root)
    ET.indent(tree, space="  ")
    tree.write(str(output_path), encoding="unicode", xml_declaration=True)

    logger.info(
        "CVAT export → %s  (labels=%d, imgs=%d, anns=%d)",
        output_path.name,
        stats["labels"],
        stats["images"],
        stats["annotations"],
    )
    return stats
