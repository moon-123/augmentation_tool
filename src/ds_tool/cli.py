"""Minimal CLI entry point for ds-tool."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from ds_tool.app.run_pipeline import run_pipeline
from ds_tool.infra.db import DatasetDB
from ds_tool.infra.image_io import image_dimensions, load_image

logger = logging.getLogger("ds_tool")


def _setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def _cmd_run(args: argparse.Namespace) -> None:
    input_dir = Path(args.input)
    output_dir = Path(args.output)

    if not input_dir.is_dir():
        logger.error("Input directory does not exist: %s", input_dir)
        sys.exit(1)

    # Temporary in-memory DB for Gate 1 (no import yet — scan images directly)
    db_path = output_dir / ".ds_tool_index.db"
    output_dir.mkdir(parents=True, exist_ok=True)

    with DatasetDB(db_path) as db:
        # Quick scan: register every image file found in input_dir
        exts = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif"}
        count = 0
        for p in sorted(input_dir.iterdir()):
            if p.suffix.lower() not in exts:
                continue
            img = load_image(p)
            w, h = image_dimensions(img)
            del img  # release immediately

            from ds_tool.domain.models import ImageRecord

            db.insert_image(
                ImageRecord(
                    image_id=p.stem,
                    file_path=str(p),
                    width=w,
                    height=h,
                )
            )
            count += 1

        logger.info("Indexed %d images from %s", count, input_dir)

        result = run_pipeline(db, output_dir)

    logger.info(
        "Done — processed=%d  skipped=%d  errors=%d",
        result.processed,
        result.skipped,
        len(result.errors),
    )
    if result.errors:
        for e in result.errors:
            logger.error("  %s", e)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="ds-tool", description="Dataset Augmenter & Post-Processor"
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command")

    run_p = sub.add_parser("run", help="Run dummy pipeline (Gate 1)")
    run_p.add_argument("--input", required=True, help="Input image directory")
    run_p.add_argument("--output", required=True, help="Output directory")

    args = parser.parse_args(argv)
    _setup_logging(args.verbose)

    if args.command == "run":
        _cmd_run(args)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
