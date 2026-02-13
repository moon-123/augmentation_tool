"""RunPipeline use case — post-process + augment, one image at a time.

Flow per image:
  SQLite fetch → load image → post-process (clip/filter/map)
  → augment (recipe / AugSettings) → clip after aug → save → release

When *output_db* is supplied the pipeline writes processed image records and
annotations there so that the export step can read augmented data.
"""

from __future__ import annotations

import logging
import random
import zlib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from ds_tool.domain.aug_settings import AugSettings
from ds_tool.domain.augmentations import (
    AugRecipe,
    apply_augmentation_pass,
    apply_recipe,
)
from ds_tool.domain.models import AnnotationRecord, ImageRecord
from ds_tool.domain.postprocess import clip_and_filter, remap_labels
from ds_tool.infra.db import DatasetDB
from ds_tool.infra.image_io import load_image, save_image

logger = logging.getLogger(__name__)


@dataclass
class PostprocessConfig:
    min_area: float = 0.0
    min_w: float = 0.0
    min_h: float = 0.0
    label_map: dict[int, int | None] = field(default_factory=dict)


@dataclass
class PipelineConfig:
    postprocess: PostprocessConfig = field(default_factory=PostprocessConfig)
    recipe: AugRecipe = field(default_factory=AugRecipe)
    aug_settings: AugSettings | None = None


@dataclass
class PipelineResult:
    processed: int
    skipped: int
    cancelled: bool
    errors: list[str]


# ------------------------------------------------------------------
# Seed derivation (deterministic across runs — no hash())
# ------------------------------------------------------------------

def _derive_seed(base_seed: int, image_id: str, repeat_idx: int) -> int:
    """Deterministic per-image seed using crc32 (not hash())."""
    return (base_seed + zlib.crc32(image_id.encode()) + repeat_idx) & 0x7FFFFFFF


# ------------------------------------------------------------------
# Main pipeline
# ------------------------------------------------------------------

def run_pipeline(
    db: DatasetDB,
    output_dir: str | Path,
    config: PipelineConfig | None = None,
    is_cancelled: Callable[[], bool] | None = None,
    on_progress: Callable[[int, int, str], None] | None = None,
    output_db: DatasetDB | None = None,
) -> PipelineResult:
    """Process every image in *db*. One image in RAM at a time.

    Args:
        db: Source dataset (read-only during processing).
        output_db: If provided, processed images/annotations are written here
            so the export step can read augmented data.
        is_cancelled: Called before each image. Return True to stop gracefully.
        on_progress: Called after each work unit with (current, total, image_id).
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    cfg = config or PipelineConfig()
    pp = cfg.postprocess
    aug = cfg.aug_settings
    aug_enabled = aug is not None and aug.enabled

    # Copy labels to output DB
    if output_db is not None:
        for lb in db.iter_labels():
            output_db.insert_label(lb)

    total_images = db.image_count()
    repeats = aug.repeat if aug_enabled else 1
    total_work = total_images * repeats

    processed = 0
    skipped = 0
    errors: list[str] = []
    was_cancelled = False
    work_idx = 0

    for img_rec in db.iter_images():
        # Safe cancellation point — before loading next image
        if is_cancelled and is_cancelled():
            was_cancelled = True
            logger.info("Pipeline cancelled at image %d/%d", work_idx, total_work)
            break

        # Load annotations once per source image (lightweight list)
        anns_orig = db.get_annotations_for_image(img_rec.image_id)
        if pp.label_map:
            anns_orig = remap_labels(anns_orig, pp.label_map)

        for rep_i in range(repeats):
            if is_cancelled and is_cancelled():
                was_cancelled = True
                break

            try:
                # 1) Load image
                img = load_image(img_rec.file_path)

                # 2) Copy annotations (original list reused per repeat)
                cur_anns = list(anns_orig)

                # 3) Augmentation
                if aug_enabled and aug is not None:
                    base_seed = aug.seed if aug.seed is not None else 0
                    per_seed = _derive_seed(base_seed, img_rec.image_id, rep_i)
                    rng = random.Random(per_seed)
                    img, cur_anns = apply_augmentation_pass(
                        img, cur_anns, aug, rng,
                    )
                elif cfg.recipe.steps:
                    # Legacy recipe path (backward compat)
                    img, cur_anns = apply_recipe(img, cur_anns, cfg.recipe)

                # 4) Post-augmentation: clip + filter
                h, w = img.shape[:2]
                if aug_enabled and aug is not None:
                    min_area = aug.min_area
                    min_w = aug.min_w
                    min_h = aug.min_h
                else:
                    min_area = pp.min_area
                    min_w = pp.min_w
                    min_h = pp.min_h
                cur_anns = clip_and_filter(
                    cur_anns, img_w=w, img_h=h,
                    min_area=min_area, min_w=min_w, min_h=min_h,
                )

                # 5) Output naming
                stem = Path(img_rec.file_path).stem
                ext = Path(img_rec.file_path).suffix
                if repeats > 1:
                    suffix = f"_aug{rep_i:02d}"
                    out_id = f"{img_rec.image_id}{suffix}"
                    out_name = f"{stem}{suffix}{ext}"
                else:
                    out_id = img_rec.image_id
                    out_name = f"{stem}{ext}"

                dst = out / out_name
                save_image(img, dst)

                # 6) Write to output DB for export
                if output_db is not None:
                    output_db.insert_image(
                        ImageRecord(out_id, str(dst), w, h),
                    )
                    out_anns = [
                        AnnotationRecord(
                            ann_id=(
                                f"{a.ann_id}_{out_id}" if repeats > 1
                                else a.ann_id
                            ),
                            image_id=out_id,
                            ann_type=a.ann_type,
                            label_id=a.label_id,
                            data=a.data,
                        )
                        for a in cur_anns
                    ]
                    if out_anns:
                        output_db.insert_annotations_batch(out_anns)

                # 7) Explicit release
                del img, cur_anns

                processed += 1
                logger.info("OK  %s", out_id)

            except Exception as exc:
                errors.append(f"{img_rec.image_id} (rep {rep_i}): {exc}")
                skipped += 1
                logger.warning("SKIP %s rep %d — %s", img_rec.image_id, rep_i, exc)

            work_idx += 1
            if on_progress:
                on_progress(work_idx, total_work, img_rec.image_id)

    return PipelineResult(
        processed=processed,
        skipped=skipped,
        cancelled=was_cancelled,
        errors=errors,
    )
