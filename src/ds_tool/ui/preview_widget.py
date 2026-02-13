"""Image preview with bbox + polygon overlay — QGraphicsView based."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QBrush, QColor, QImage, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsView,
)

from ds_tool.domain.models import AnnotationRecord

# Distinct colours for labels (cycled if more labels than colours)
_COLORS = [
    QColor(255, 0, 0),
    QColor(0, 255, 0),
    QColor(0, 0, 255),
    QColor(255, 255, 0),
    QColor(255, 0, 255),
    QColor(0, 255, 255),
    QColor(255, 128, 0),
    QColor(128, 0, 255),
]


def _ndarray_to_qpixmap(img: np.ndarray) -> QPixmap:
    """Convert BGR numpy image to QPixmap."""
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    h, w, ch = rgb.shape
    bpl = ch * w  # bytes per line
    qimg = QImage(rgb.data, w, h, bpl, QImage.Format.Format_RGB888).copy()
    return QPixmap.fromImage(qimg)


class PreviewWidget(QGraphicsView):
    """Displays one image with optional bbox/polygon overlays."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._pixmap_item: QGraphicsPixmapItem | None = None
        self._overlay_items: list[QGraphicsItem] = []
        self._show_overlays = True

        self.setRenderHint(self.renderHints())
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def load_image_file(self, path: str | Path) -> None:
        """Load an image from disk and display it."""
        img = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if img is None:
            return
        self.set_image(img)

    def set_image(self, img: np.ndarray) -> None:
        """Display a numpy BGR image."""
        self._clear()
        pm = _ndarray_to_qpixmap(img)
        self._pixmap_item = self._scene.addPixmap(pm)
        self.fitInView(self._pixmap_item, Qt.AspectRatioMode.KeepAspectRatio)

    def set_bboxes(self, anns: list[AnnotationRecord]) -> None:
        """Draw bbox rectangles and polygon outlines on top of the image."""
        self._clear_overlays()
        for ann in anns:
            color = _COLORS[ann.label_id % len(_COLORS)]
            pen = QPen(color, 2)

            if ann.ann_type == "bbox":
                d = ann.data
                x = d["x_min"]
                y = d["y_min"]
                w = d["x_max"] - d["x_min"]
                h = d["y_max"] - d["y_min"]
                item = self._scene.addRect(x, y, w, h, pen)
                item.setVisible(self._show_overlays)
                self._overlay_items.append(item)

            elif ann.ann_type == "polygon":
                points = ann.data.get("points", [])
                if len(points) < 3:
                    continue
                qpoly = QPolygonF([QPointF(p[0], p[1]) for p in points])
                fill = QColor(color)
                fill.setAlpha(40)
                brush = QBrush(fill)
                item = self._scene.addPolygon(qpoly, pen, brush)
                item.setVisible(self._show_overlays)
                self._overlay_items.append(item)

    def toggle_bboxes(self, visible: bool) -> None:
        self._show_overlays = visible
        for item in self._overlay_items:
            item.setVisible(visible)

    # ------------------------------------------------------------------

    def _clear(self) -> None:
        self._scene.clear()
        self._pixmap_item = None
        self._overlay_items.clear()

    def _clear_overlays(self) -> None:
        for item in self._overlay_items:
            self._scene.removeItem(item)
        self._overlay_items.clear()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self._pixmap_item:
            self.fitInView(self._pixmap_item, Qt.AspectRatioMode.KeepAspectRatio)
