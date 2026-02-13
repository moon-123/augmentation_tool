# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for ds-tool — Linux CLI-only build.

Differences from ds_tool.spec (Windows GUI):
  - Entry point: cli.py (not __main__.py)
  - console=True (CLI needs stdout/stderr)
  - PySide6 / UI modules excluded (headless)
  - Output name: ds-tool (no .exe extension)

Build:
    pyinstaller ds_tool_linux.spec --noconfirm --clean

Output:
    dist/ds-tool/ds-tool   (onedir mode)

IMPORTANT — glibc constraint:
    The resulting binary is linked against the build host's glibc.
    It will only run on systems with the SAME or NEWER glibc version.
    Build on the oldest target OS (e.g. Ubuntu 20.04 / glibc 2.31)
    for maximum portability.
"""

from pathlib import Path

block_cipher = None

SRC = str(Path("src").resolve())

a = Analysis(
    ["src/ds_tool/cli.py"],
    pathex=[SRC],
    binaries=[],
    datas=[],
    hiddenimports=[
        # --- app layer ---
        "ds_tool.app.run_pipeline",
        # --- domain layer ---
        "ds_tool.domain.models",
        "ds_tool.domain.transforms",
        "ds_tool.domain.augmentations",
        "ds_tool.domain.aug_settings",
        "ds_tool.domain.postprocess",
        "ds_tool.domain.polygon",
        # --- infra layer ---
        "ds_tool.infra.db",
        "ds_tool.infra.image_io",
        "ds_tool.infra.formats.coco",
        "ds_tool.infra.formats.yolo",
        "ds_tool.infra.formats.voc",
        "ds_tool.infra.formats.cvat_xml",
        "ds_tool.infra.formats.yolo_seg",
        # --- third-party ---
        "ijson",
        "ijson.backends",
        "ijson.backends.python",
        "pydantic",
        "pydantic.deprecated.decorator",
        "yaml",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # --- UI / Qt (not needed for CLI) ---
        "PySide6",
        "shiboken6",
        "ds_tool.ui",
        "ds_tool.ui.main_window",
        "ds_tool.ui.aug_panel",
        "ds_tool.ui.preview_widget",
        "ds_tool.ui.worker",
        # --- unused heavy packages ---
        "tkinter",
        "matplotlib",
        "scipy",
        "pandas",
        "IPython",
        "notebook",
        "pytest",
        "ruff",
    ],
    noarchive=False,
    optimize=0,
    cipher=block_cipher,
)

pyz = PYZ(a.pure, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ds-tool",
    debug=False,
    bootloader_ignore_signals=False,
    strip=True,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=True,
    upx=False,
    upx_exclude=[],
    name="ds-tool",
)
