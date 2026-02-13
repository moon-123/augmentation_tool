"""Background worker for pipeline execution — runs in QThread.

Signals progress/log to the UI thread. Supports safe cancellation.
Dispatches to the correct import/export format handler.

When augmentation is enabled an *output DB* is created so that the export
step reads augmented annotations instead of the originals.
"""

from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Signal

from ds_tool.app.run_pipeline import PipelineConfig, PipelineResult, run_pipeline
from ds_tool.infra.db import DatasetDB
from ds_tool.infra.formats.coco import export_coco, import_coco_streaming
from ds_tool.infra.formats.cvat_xml import export_cvat_xml, import_cvat_xml
from ds_tool.infra.formats.voc import export_voc, import_voc
from ds_tool.infra.formats.yolo import export_yolo, import_yolo
from ds_tool.infra.formats.yolo_seg import export_yolo_seg, import_yolo_seg


class PipelineWorker(QObject):
    """Runs import + pipeline + export in a background thread."""

    # Signals (thread-safe Qt signal dispatch)
    progress = Signal(int, int, str)  # current, total, image_id
    log = Signal(str)
    finished = Signal(object)  # PipelineResult
    error = Signal(str)

    def __init__(
        self,
        input_path: str,
        image_root: str,
        output_dir: str,
        input_format: str = "coco",
        output_format: str = "coco",
        config: PipelineConfig | None = None,
    ) -> None:
        super().__init__()
        self._input_path = input_path
        self._image_root = image_root
        self._output_dir = output_dir
        self._input_format = input_format
        self._output_format = output_format
        self._config = config
        self._cancel_flag = threading.Event()

    def cancel(self) -> None:
        """Request graceful cancellation (checked between images)."""
        self._cancel_flag.set()

    def is_cancelled(self) -> bool:
        return self._cancel_flag.is_set()

    def run(self) -> None:
        """Entry point — called on the worker thread."""
        try:
            import_db_path = Path(self._output_dir) / ".ds_tool_index.db"
            output_db_path = Path(self._output_dir) / ".ds_tool_output.db"
            Path(self._output_dir).mkdir(parents=True, exist_ok=True)

            # Remove stale output DB from a previous run
            output_db_path.unlink(missing_ok=True)

            aug_enabled = (
                self._config is not None
                and self._config.aug_settings is not None
                and self._config.aug_settings.enabled
            )

            with DatasetDB(import_db_path) as db:
                # Import
                self.log.emit(f"Importing dataset ({self._input_format})...")
                stats = self._do_import(db)
                self.log.emit(
                    f"Import done: {stats.get('images', 0)} images, "
                    f"{stats.get('annotations', 0)} annotations"
                )

                if self.is_cancelled():
                    self.finished.emit(
                        PipelineResult(0, 0, cancelled=True, errors=[]),
                    )
                    return

                # Run pipeline with output DB
                with DatasetDB(output_db_path) as out_db:
                    self.log.emit("Running pipeline...")
                    result = run_pipeline(
                        db,
                        self._output_dir,
                        config=self._config,
                        is_cancelled=self.is_cancelled,
                        on_progress=self._on_progress,
                        output_db=out_db,
                    )

                    if not result.cancelled:
                        # Export from output DB when augmented,
                        # else from import DB (original annotations)
                        export_db = out_db if aug_enabled else db
                        self.log.emit(f"Exporting ({self._output_format})...")
                        self._do_export(export_db)

                self.finished.emit(result)

        except Exception as exc:
            self.error.emit(str(exc))

    def _do_import(self, db: DatasetDB) -> dict[str, int]:
        fmt = self._input_format.lower()
        img_root = self._image_root or None
        if fmt == "coco":
            return import_coco_streaming(self._input_path, db, image_root=img_root)
        if fmt == "yolo":
            return import_yolo(self._input_path, db, images_dir=img_root)
        if fmt == "voc":
            return import_voc(self._input_path, db, image_root=img_root)
        if fmt in ("cvat", "cvat xml"):
            return import_cvat_xml(self._input_path, db, image_root=img_root)
        if fmt == "yolo seg":
            return import_yolo_seg(self._input_path, db, images_dir=img_root)
        raise ValueError(f"Unknown input format: {fmt}")

    def _do_export(self, db: DatasetDB) -> dict[str, int]:
        fmt = self._output_format.lower()
        if fmt == "coco":
            out_path = Path(self._output_dir) / "annotations.json"
            return export_coco(db, out_path)
        if fmt == "yolo":
            return export_yolo(db, self._output_dir)
        if fmt == "voc":
            out_dir = Path(self._output_dir) / "annotations"
            return export_voc(db, out_dir)
        if fmt in ("cvat", "cvat xml"):
            out_path = Path(self._output_dir) / "annotations.xml"
            return export_cvat_xml(db, out_path)
        if fmt == "yolo seg":
            return export_yolo_seg(db, self._output_dir)
        raise ValueError(f"Unknown output format: {fmt}")

    def _on_progress(self, current: int, total: int, image_id: str) -> None:
        self.progress.emit(current, total, image_id)
        self.log.emit(f"[{current}/{total}] {image_id}")


def start_worker(worker: PipelineWorker) -> QThread:
    """Create a QThread, move the worker into it, and start."""
    thread = QThread()
    worker.moveToThread(thread)
    thread.started.connect(worker.run)
    worker.finished.connect(thread.quit)
    worker.error.connect(thread.quit)
    thread.start()
    return thread
