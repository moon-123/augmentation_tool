"""SQLite on-disk index — schema + minimal CRUD.

Design:
- All annotation metadata lives on disk, never fully in RAM.
- Query by image_id to load one image's annotations at a time.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from pathlib import Path

from ds_tool.domain.models import AnnotationRecord, ImageRecord, LabelRecord

_SCHEMA = """\
CREATE TABLE IF NOT EXISTS images (
    image_id TEXT PRIMARY KEY,
    file_path TEXT NOT NULL,
    width     INTEGER NOT NULL,
    height    INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS labels (
    label_id INTEGER PRIMARY KEY,
    name     TEXT NOT NULL,
    color    TEXT
);

CREATE TABLE IF NOT EXISTS annotations (
    ann_id    TEXT PRIMARY KEY,
    image_id  TEXT NOT NULL,
    ann_type  TEXT NOT NULL,
    label_id  INTEGER NOT NULL,
    data_json TEXT NOT NULL DEFAULT '{}',
    FOREIGN KEY (image_id) REFERENCES images(image_id),
    FOREIGN KEY (label_id) REFERENCES labels(label_id)
);

CREATE INDEX IF NOT EXISTS idx_ann_image ON annotations(image_id);
CREATE INDEX IF NOT EXISTS idx_ann_label ON annotations(label_id);
"""


class DatasetDB:
    """Thin wrapper around a single SQLite database file."""

    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._conn: sqlite3.Connection | None = None

    # -- lifecycle --------------------------------------------------------

    def open(self) -> None:
        self._conn = sqlite3.connect(str(self._path))
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.executescript(_SCHEMA)

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def __enter__(self) -> DatasetDB:
        self.open()
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            raise RuntimeError("DatasetDB is not open. Call open() first.")
        return self._conn

    # -- batch transaction ------------------------------------------------

    def begin_batch(self) -> None:
        """Start a deferred transaction for bulk inserts (no per-row commit)."""
        self.conn.execute("BEGIN")

    def end_batch(self) -> None:
        """Commit the current batch transaction."""
        self.conn.commit()

    def insert_image_raw(self, img: ImageRecord) -> None:
        """Insert without auto-commit — use inside begin_batch/end_batch."""
        self.conn.execute(
            "INSERT OR REPLACE INTO images"
            " (image_id, file_path, width, height) VALUES (?, ?, ?, ?)",
            (img.image_id, img.file_path, img.width, img.height),
        )

    def insert_label_raw(self, label: LabelRecord) -> None:
        """Insert without auto-commit — use inside begin_batch/end_batch."""
        self.conn.execute(
            "INSERT OR REPLACE INTO labels (label_id, name, color) VALUES (?, ?, ?)",
            (label.label_id, label.name, label.color),
        )

    def insert_annotation_raw(self, ann: AnnotationRecord) -> None:
        """Insert without auto-commit — use inside begin_batch/end_batch."""
        self.conn.execute(
            "INSERT OR REPLACE INTO annotations "
            "(ann_id, image_id, ann_type, label_id, data_json) VALUES (?, ?, ?, ?, ?)",
            (ann.ann_id, ann.image_id, ann.ann_type, ann.label_id, json.dumps(ann.data)),
        )

    # -- labels -----------------------------------------------------------

    def insert_label(self, label: LabelRecord) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO labels (label_id, name, color) VALUES (?, ?, ?)",
            (label.label_id, label.name, label.color),
        )
        self.conn.commit()

    def get_label(self, label_id: int) -> LabelRecord | None:
        row = self.conn.execute(
            "SELECT label_id, name, color FROM labels WHERE label_id = ?",
            (label_id,),
        ).fetchone()
        if row is None:
            return None
        return LabelRecord(label_id=row[0], name=row[1], color=row[2])

    def iter_labels(self) -> Iterator[LabelRecord]:
        cursor = self.conn.execute("SELECT label_id, name, color FROM labels")
        while True:
            row = cursor.fetchone()
            if row is None:
                break
            yield LabelRecord(label_id=row[0], name=row[1], color=row[2])

    # -- images -----------------------------------------------------------

    def insert_image(self, img: ImageRecord) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO images"
            " (image_id, file_path, width, height) VALUES (?, ?, ?, ?)",
            (img.image_id, img.file_path, img.width, img.height),
        )
        self.conn.commit()

    def get_image(self, image_id: str) -> ImageRecord | None:
        row = self.conn.execute(
            "SELECT image_id, file_path, width, height FROM images WHERE image_id = ?",
            (image_id,),
        ).fetchone()
        if row is None:
            return None
        return ImageRecord(image_id=row[0], file_path=row[1], width=row[2], height=row[3])

    def iter_images(self) -> Iterator[ImageRecord]:
        """Yield images one by one — never loads the full list into RAM."""
        cursor = self.conn.execute("SELECT image_id, file_path, width, height FROM images")
        while True:
            row = cursor.fetchone()
            if row is None:
                break
            yield ImageRecord(image_id=row[0], file_path=row[1], width=row[2], height=row[3])

    def image_count(self) -> int:
        row = self.conn.execute("SELECT COUNT(*) FROM images").fetchone()
        return row[0] if row else 0

    # -- annotations ------------------------------------------------------

    def insert_annotation(self, ann: AnnotationRecord) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO annotations "
            "(ann_id, image_id, ann_type, label_id, data_json) VALUES (?, ?, ?, ?, ?)",
            (ann.ann_id, ann.image_id, ann.ann_type, ann.label_id, json.dumps(ann.data)),
        )
        self.conn.commit()

    def insert_annotations_batch(self, anns: list[AnnotationRecord]) -> None:
        self.conn.executemany(
            "INSERT OR REPLACE INTO annotations "
            "(ann_id, image_id, ann_type, label_id, data_json) VALUES (?, ?, ?, ?, ?)",
            [(a.ann_id, a.image_id, a.ann_type, a.label_id, json.dumps(a.data)) for a in anns],
        )
        self.conn.commit()

    def get_annotations_for_image(self, image_id: str) -> list[AnnotationRecord]:
        rows = self.conn.execute(
            "SELECT ann_id, image_id, ann_type, label_id, data_json "
            "FROM annotations WHERE image_id = ?",
            (image_id,),
        ).fetchall()
        return [
            AnnotationRecord(
                ann_id=r[0],
                image_id=r[1],
                ann_type=r[2],
                label_id=r[3],
                data=json.loads(r[4]),
            )
            for r in rows
        ]

    def iter_all_annotations(self) -> Iterator[AnnotationRecord]:
        """Yield every annotation one by one — for export."""
        cursor = self.conn.execute(
            "SELECT ann_id, image_id, ann_type, label_id, data_json FROM annotations"
        )
        while True:
            row = cursor.fetchone()
            if row is None:
                break
            yield AnnotationRecord(
                ann_id=row[0],
                image_id=row[1],
                ann_type=row[2],
                label_id=row[3],
                data=json.loads(row[4]),
            )

    def annotation_count(self) -> int:
        row = self.conn.execute("SELECT COUNT(*) FROM annotations").fetchone()
        return row[0] if row else 0
