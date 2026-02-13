"""Main application window.

Layout:
  Left panel:  Input / Output / Augmentation / Actions  (scrollable)
  Right panel: Preview (image + bbox overlay toggle)
  Bottom:      Progress bar + scrollable log
"""

from __future__ import annotations

import random
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ds_tool.app.run_pipeline import PipelineConfig, PipelineResult
from ds_tool.domain.augmentations import apply_augmentation_pass
from ds_tool.domain.postprocess import clip_and_filter
from ds_tool.infra.db import DatasetDB
from ds_tool.infra.formats.coco import import_coco_streaming
from ds_tool.infra.formats.cvat_xml import import_cvat_xml
from ds_tool.infra.formats.voc import import_voc
from ds_tool.infra.formats.yolo import import_yolo
from ds_tool.infra.formats.yolo_seg import import_yolo_seg
from ds_tool.infra.image_io import load_image
from ds_tool.ui.aug_panel import AugmentationPanel
from ds_tool.ui.preview_widget import PreviewWidget
from ds_tool.ui.worker import PipelineWorker, start_worker

_FORMATS = ["COCO", "YOLO", "VOC", "CVAT XML", "YOLO Seg"]

# Input field config per format: (label_path, placeholder_path, label_root, placeholder_root)
_INPUT_HINTS: dict[str, tuple[str, str, str, str]] = {
    "COCO": ("COCO JSON:", "Select JSON...", "Image root:", "Images folder..."),
    "YOLO": ("Dataset dir:", "YOLO root...", "Images dir:", "images/ folder..."),
    "VOC": ("Annotations dir:", "VOC XMLs folder...", "Image root:", "Images folder..."),
    "CVAT XML": ("CVAT XML:", "Select XML...", "Image root:", "Images folder..."),
    "YOLO Seg": ("Dataset dir:", "YOLO Seg root...", "Images dir:", "images/ folder..."),
}


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("ds-tool — Dataset Augmenter")
        self.setMinimumSize(960, 640)

        self._worker: PipelineWorker | None = None
        self._thread = None
        self._preview_db: DatasetDB | None = None
        self._preview_db_path: str | None = None

        self._build_ui()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        root.addWidget(splitter, stretch=1)

        # --- Left panel (scrollable) ---
        left_inner = QWidget()
        left_lay = QVBoxLayout(left_inner)

        # Input
        grp_in = QGroupBox("Input")
        gin = QVBoxLayout(grp_in)

        row_infmt = QHBoxLayout()
        row_infmt.addWidget(QLabel("Format:"))
        self._cmb_in_fmt = QComboBox()
        self._cmb_in_fmt.addItems(_FORMATS)
        self._cmb_in_fmt.currentTextChanged.connect(self._on_input_format_changed)
        row_infmt.addWidget(self._cmb_in_fmt)
        row_infmt.addStretch()
        gin.addLayout(row_infmt)

        row_path = QHBoxLayout()
        self._lbl_path = QLabel("COCO JSON:")
        row_path.addWidget(self._lbl_path)
        self._txt_path = QLineEdit()
        self._txt_path.setPlaceholderText("Select instances JSON...")
        row_path.addWidget(self._txt_path, stretch=1)
        self._btn_browse_path = QPushButton("Browse")
        self._btn_browse_path.clicked.connect(self._browse_input_path)
        row_path.addWidget(self._btn_browse_path)
        gin.addLayout(row_path)

        row_imgroot = QHBoxLayout()
        self._lbl_imgroot = QLabel("Image root:")
        row_imgroot.addWidget(self._lbl_imgroot)
        self._txt_imgroot = QLineEdit()
        self._txt_imgroot.setPlaceholderText("Folder containing images...")
        row_imgroot.addWidget(self._txt_imgroot, stretch=1)
        btn_imgroot = QPushButton("Browse")
        btn_imgroot.clicked.connect(self._browse_imgroot)
        row_imgroot.addWidget(btn_imgroot)
        gin.addLayout(row_imgroot)

        left_lay.addWidget(grp_in)

        # Output
        grp_out = QGroupBox("Output")
        gout = QVBoxLayout(grp_out)

        row_out = QHBoxLayout()
        row_out.addWidget(QLabel("Output dir:"))
        self._txt_output = QLineEdit()
        self._txt_output.setPlaceholderText("Select output directory...")
        row_out.addWidget(self._txt_output, stretch=1)
        btn_out = QPushButton("Browse")
        btn_out.clicked.connect(self._browse_output)
        row_out.addWidget(btn_out)
        gout.addLayout(row_out)

        row_fmt = QHBoxLayout()
        row_fmt.addWidget(QLabel("Format:"))
        self._cmb_fmt = QComboBox()
        self._cmb_fmt.addItems(_FORMATS)
        row_fmt.addWidget(self._cmb_fmt)
        row_fmt.addStretch()
        gout.addLayout(row_fmt)

        left_lay.addWidget(grp_out)

        # Augmentation panel
        self._aug_panel = AugmentationPanel()
        left_lay.addWidget(self._aug_panel)

        # Actions
        grp_act = QGroupBox("Actions")
        gact = QHBoxLayout(grp_act)

        self._btn_preview = QPushButton("Preview")
        self._btn_preview.clicked.connect(self._do_preview)
        gact.addWidget(self._btn_preview)

        self._btn_preview_aug = QPushButton("Preview Aug")
        self._btn_preview_aug.clicked.connect(self._do_preview_aug)
        gact.addWidget(self._btn_preview_aug)

        self._btn_run = QPushButton("Run")
        self._btn_run.clicked.connect(self._do_run)
        gact.addWidget(self._btn_run)

        self._btn_cancel = QPushButton("Cancel")
        self._btn_cancel.setEnabled(False)
        self._btn_cancel.clicked.connect(self._do_cancel)
        gact.addWidget(self._btn_cancel)

        self._btn_reset_aug = QPushButton("Reset Defaults")
        self._btn_reset_aug.clicked.connect(self._aug_panel.reset_defaults)
        gact.addWidget(self._btn_reset_aug)

        left_lay.addWidget(grp_act)
        left_lay.addStretch()

        # Wrap left panel in scroll area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(left_inner)
        splitter.addWidget(scroll)

        # --- Right panel: preview ---
        right = QWidget()
        right_lay = QVBoxLayout(right)

        self._chk_bbox = QCheckBox("Show BBoxes")
        self._chk_bbox.setChecked(True)
        self._chk_bbox.toggled.connect(self._toggle_bboxes)
        right_lay.addWidget(self._chk_bbox)

        self._preview = PreviewWidget()
        right_lay.addWidget(self._preview, stretch=1)

        splitter.addWidget(right)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)

        # --- Bottom: progress + log ---
        self._progress = QProgressBar()
        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        root.addWidget(self._progress)

        self._log = QTextEdit()
        self._log.setReadOnly(True)
        self._log.setMaximumHeight(150)
        root.addWidget(self._log)

    # ------------------------------------------------------------------
    # Input format change
    # ------------------------------------------------------------------

    @Slot(str)
    def _on_input_format_changed(self, fmt: str) -> None:
        hints = _INPUT_HINTS.get(fmt, _INPUT_HINTS["COCO"])
        self._lbl_path.setText(hints[0])
        self._txt_path.setPlaceholderText(hints[1])
        self._lbl_imgroot.setText(hints[2])
        self._txt_imgroot.setPlaceholderText(hints[3])

    # ------------------------------------------------------------------
    # Browse helpers
    # ------------------------------------------------------------------

    @Slot()
    def _browse_input_path(self) -> None:
        fmt = self._cmb_in_fmt.currentText()
        if fmt in ("COCO", "CVAT XML"):
            filt = "JSON Files (*.json)" if fmt == "COCO" else "XML Files (*.xml)"
            path, _ = QFileDialog.getOpenFileName(self, f"Select {fmt} file", "", filt)
            if path:
                self._txt_path.setText(path)
                if not self._txt_imgroot.text():
                    self._txt_imgroot.setText(str(Path(path).parent))
        else:
            d = QFileDialog.getExistingDirectory(self, f"Select {fmt} directory")
            if d:
                self._txt_path.setText(d)

    @Slot()
    def _browse_imgroot(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Select Image Root")
        if d:
            self._txt_imgroot.setText(d)

    @Slot()
    def _browse_output(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Select Output Directory")
        if d:
            self._txt_output.setText(d)

    # ------------------------------------------------------------------
    # Preview (original)
    # ------------------------------------------------------------------

    @Slot()
    def _do_preview(self) -> None:
        input_path = self._txt_path.text().strip()
        img_root = self._txt_imgroot.text().strip()
        if not input_path:
            QMessageBox.warning(self, "Preview", "Select input path first.")
            return

        in_fmt = self._cmb_in_fmt.currentText()
        self._append_log(f"Loading dataset ({in_fmt}) for preview...")

        # Import into a temp DB
        self._close_preview_db()
        tmp = tempfile.mktemp(suffix=".db")
        self._preview_db_path = tmp
        db = DatasetDB(tmp)
        db.open()

        try:
            self._import_for_preview(db, in_fmt, input_path, img_root)
        except Exception as exc:
            self._append_log(f"Import error: {exc}")
            db.close()
            return

        self._preview_db = db

        # Show first image
        first = None
        for rec in db.iter_images():
            first = rec
            break

        if first is None:
            self._append_log("No images found in dataset.")
            return

        try:
            img_np = load_image(first.file_path)
        except Exception as exc:
            self._append_log(f"Cannot load image: {exc}")
            return

        self._preview.set_image(img_np)
        del img_np  # release

        anns = db.get_annotations_for_image(first.image_id)
        self._preview.set_bboxes(anns)

        self._append_log(
            f"Preview: {first.image_id} ({first.width}x{first.height}), {len(anns)} bbox(es)"
        )

    # ------------------------------------------------------------------
    # Preview Augmented
    # ------------------------------------------------------------------

    @Slot()
    def _do_preview_aug(self) -> None:
        """Preview augmentation on the first image (no disk save)."""
        if not self._preview_db:
            QMessageBox.warning(
                self, "Preview Aug", "Load a dataset first (click Preview).",
            )
            return

        settings = self._aug_panel.to_settings()
        if not settings.enabled:
            self._append_log("Augmentation is disabled — enable the panel first.")
            return

        errs = settings.validate()
        if errs:
            QMessageBox.warning(
                self, "Validation", "\n".join(errs),
            )
            return

        first = None
        for rec in self._preview_db.iter_images():
            first = rec
            break

        if first is None:
            self._append_log("No images in preview DB.")
            return

        try:
            img = load_image(first.file_path)
        except Exception as exc:
            self._append_log(f"Cannot load image: {exc}")
            return

        anns = self._preview_db.get_annotations_for_image(first.image_id)

        # Fixed preview seed (42 when user leaves seed empty)
        seed = settings.seed if settings.seed is not None else 42
        rng = random.Random(seed)
        img, anns = apply_augmentation_pass(img, anns, settings, rng)

        # Post-augmentation clip & filter
        h, w = img.shape[:2]
        anns = clip_and_filter(
            anns, img_w=w, img_h=h,
            min_area=settings.min_area,
            min_w=settings.min_w,
            min_h=settings.min_h,
        )

        self._preview.set_image(img)
        self._preview.set_bboxes(anns)
        del img

        self._append_log(
            f"Preview Aug: {first.image_id} (seed={seed}), {len(anns)} bbox(es) after aug"
        )

    # ------------------------------------------------------------------
    # Shared preview helpers
    # ------------------------------------------------------------------

    def _import_for_preview(
        self, db: DatasetDB, fmt: str, input_path: str, img_root: str
    ) -> None:
        root = img_root or None
        if fmt == "COCO":
            import_coco_streaming(input_path, db, image_root=root)
        elif fmt == "YOLO":
            import_yolo(input_path, db, images_dir=root)
        elif fmt == "VOC":
            import_voc(input_path, db, image_root=root)
        elif fmt == "CVAT XML":
            import_cvat_xml(input_path, db, image_root=root)
        elif fmt == "YOLO Seg":
            import_yolo_seg(input_path, db, images_dir=root)

    @Slot(bool)
    def _toggle_bboxes(self, checked: bool) -> None:
        self._preview.toggle_bboxes(checked)

    # ------------------------------------------------------------------
    # Run / Cancel
    # ------------------------------------------------------------------

    @Slot()
    def _do_run(self) -> None:
        input_path = self._txt_path.text().strip()
        img_root = self._txt_imgroot.text().strip()
        output_dir = self._txt_output.text().strip()

        if not input_path or not output_dir:
            QMessageBox.warning(self, "Run", "Select input path and output directory.")
            return

        in_fmt = self._cmb_in_fmt.currentText().lower()
        out_fmt = self._cmb_fmt.currentText().lower()

        # Build config with augmentation settings
        aug_settings = self._aug_panel.to_settings()
        if aug_settings.enabled:
            errs = aug_settings.validate()
            if errs:
                QMessageBox.warning(self, "Validation", "\n".join(errs))
                return

        config = PipelineConfig(aug_settings=aug_settings)

        self._btn_run.setEnabled(False)
        self._btn_cancel.setEnabled(True)
        self._progress.setValue(0)
        self._append_log("Starting pipeline...")

        worker = PipelineWorker(
            input_path=input_path,
            image_root=img_root,
            output_dir=output_dir,
            input_format=in_fmt,
            output_format=out_fmt,
            config=config,
        )
        worker.progress.connect(self._on_progress)
        worker.log.connect(self._append_log)
        worker.finished.connect(self._on_finished)
        worker.error.connect(self._on_error)

        self._worker = worker
        self._thread = start_worker(worker)

    @Slot()
    def _do_cancel(self) -> None:
        if self._worker:
            self._worker.cancel()
            self._append_log("Cancel requested — waiting for current image...")
            self._btn_cancel.setEnabled(False)

    @Slot(int, int, str)
    def _on_progress(self, current: int, total: int, image_id: str) -> None:
        if total > 0:
            self._progress.setValue(int(current / total * 100))

    @Slot(object)
    def _on_finished(self, result: PipelineResult) -> None:
        self._btn_run.setEnabled(True)
        self._btn_cancel.setEnabled(False)
        self._progress.setValue(100 if not result.cancelled else self._progress.value())
        status = "CANCELLED" if result.cancelled else "DONE"
        self._append_log(
            f"Pipeline {status}: processed={result.processed}, "
            f"skipped={result.skipped}, errors={len(result.errors)}"
        )
        for e in result.errors:
            self._append_log(f"  ERROR: {e}")
        self._worker = None
        self._thread = None

    @Slot(str)
    def _on_error(self, msg: str) -> None:
        self._btn_run.setEnabled(True)
        self._btn_cancel.setEnabled(False)
        self._append_log(f"PIPELINE ERROR: {msg}")
        self._worker = None
        self._thread = None

    # ------------------------------------------------------------------
    # Log
    # ------------------------------------------------------------------

    def _append_log(self, text: str) -> None:
        self._log.append(text)
        sb = self._log.verticalScrollBar()
        sb.setValue(sb.maximum())

    # ------------------------------------------------------------------
    # Cleanup
    # ------------------------------------------------------------------

    def _close_preview_db(self) -> None:
        if self._preview_db:
            self._preview_db.close()
            self._preview_db = None
        if self._preview_db_path:
            Path(self._preview_db_path).unlink(missing_ok=True)
            self._preview_db_path = None

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._worker:
            self._worker.cancel()
        self._close_preview_db()
        super().closeEvent(event)
