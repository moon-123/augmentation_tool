# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for ds-tool (CVAT Dataset Augmenter & Post-Processor).

Build:
    pyinstaller ds_tool.spec --noconfirm --clean

Output:
    dist/ds_tool/ds_tool.exe   (onedir mode)
"""

import sys
from pathlib import Path

block_cipher = None

# Project source root
SRC = str(Path("src").resolve())

a = Analysis(
    ["src/ds_tool/__main__.py"],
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
        # --- ui layer ---
        "ds_tool.ui.main_window",
        "ds_tool.ui.aug_panel",
        "ds_tool.ui.preview_widget",
        "ds_tool.ui.worker",
        # --- third-party hidden imports ---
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
    name="ds_tool",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="ds_tool",
)
