"""Augmentation & Postprocess settings panel.

Checkable QGroupBox that maps 1:1 to :class:`AugSettings`.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QVBoxLayout,
)

from ds_tool.domain.aug_settings import AugSettings

# Default settings instance used for reset
_DEFAULTS = AugSettings()


class AugmentationPanel(QGroupBox):
    """Augmentation settings panel — checkable GroupBox (master toggle)."""

    def __init__(self, parent=None) -> None:
        super().__init__("Augmentation", parent)
        self.setCheckable(True)
        self.setChecked(False)
        self._build_ui()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setSpacing(4)

        # -- Seed & Repeat --
        row_top = QHBoxLayout()
        row_top.addWidget(QLabel("Seed:"))
        self._txt_seed = QLineEdit()
        self._txt_seed.setPlaceholderText("empty = random")
        self._txt_seed.setMaximumWidth(90)
        row_top.addWidget(self._txt_seed)
        row_top.addSpacing(12)
        row_top.addWidget(QLabel("Repeat:"))
        self._spn_repeat = QSpinBox()
        self._spn_repeat.setRange(1, 100)
        self._spn_repeat.setValue(_DEFAULTS.repeat)
        row_top.addWidget(self._spn_repeat)
        row_top.addStretch()
        root.addLayout(row_top)

        # -- Geometry section --
        root.addWidget(self._separator("Geometry"))

        # Flip H
        row_flip = QHBoxLayout()
        self._chk_flip_h = QCheckBox("Flip H")
        row_flip.addWidget(self._chk_flip_h)
        row_flip.addWidget(QLabel("p:"))
        self._spn_flip_h_p = self._prob_spin(_DEFAULTS.flip_h_p)
        row_flip.addWidget(self._spn_flip_h_p)
        row_flip.addStretch()
        root.addLayout(row_flip)

        # Rotate
        row_rot = QHBoxLayout()
        self._chk_rotate = QCheckBox("Rotate")
        row_rot.addWidget(self._chk_rotate)
        row_rot.addWidget(QLabel("p:"))
        self._spn_rotate_p = self._prob_spin(_DEFAULTS.rotate_p)
        row_rot.addWidget(self._spn_rotate_p)
        row_rot.addSpacing(8)
        row_rot.addWidget(QLabel("range:"))
        self._spn_rot_min = self._deg_spin(_DEFAULTS.rotate_deg_min)
        row_rot.addWidget(self._spn_rot_min)
        row_rot.addWidget(QLabel("~"))
        self._spn_rot_max = self._deg_spin(_DEFAULTS.rotate_deg_max)
        row_rot.addWidget(self._spn_rot_max)
        row_rot.addStretch()
        root.addLayout(row_rot)

        # Scale
        row_sc = QHBoxLayout()
        self._chk_scale = QCheckBox("Scale")
        row_sc.addWidget(self._chk_scale)
        row_sc.addWidget(QLabel("p:"))
        self._spn_scale_p = self._prob_spin(_DEFAULTS.scale_p)
        row_sc.addWidget(self._spn_scale_p)
        row_sc.addSpacing(8)
        row_sc.addWidget(QLabel("range:"))
        self._spn_scale_min = self._factor_spin(_DEFAULTS.scale_min)
        row_sc.addWidget(self._spn_scale_min)
        row_sc.addWidget(QLabel("~"))
        self._spn_scale_max = self._factor_spin(_DEFAULTS.scale_max)
        row_sc.addWidget(self._spn_scale_max)
        row_sc.addStretch()
        root.addLayout(row_sc)

        # -- Photometric section --
        root.addWidget(self._separator("Photometric"))

        # Brightness
        row_br = QHBoxLayout()
        self._chk_brightness = QCheckBox("Brightness")
        row_br.addWidget(self._chk_brightness)
        row_br.addWidget(QLabel("p:"))
        self._spn_brightness_p = self._prob_spin(_DEFAULTS.brightness_p)
        row_br.addWidget(self._spn_brightness_p)
        row_br.addSpacing(8)
        row_br.addWidget(QLabel("delta:"))
        self._spn_brightness_delta = self._factor_spin(_DEFAULTS.brightness_delta)
        row_br.addWidget(self._spn_brightness_delta)
        row_br.addStretch()
        root.addLayout(row_br)

        # Contrast
        row_ct = QHBoxLayout()
        self._chk_contrast = QCheckBox("Contrast")
        row_ct.addWidget(self._chk_contrast)
        row_ct.addWidget(QLabel("p:"))
        self._spn_contrast_p = self._prob_spin(_DEFAULTS.contrast_p)
        row_ct.addWidget(self._spn_contrast_p)
        row_ct.addSpacing(8)
        row_ct.addWidget(QLabel("range:"))
        self._spn_contrast_min = self._factor_spin(_DEFAULTS.contrast_min)
        row_ct.addWidget(self._spn_contrast_min)
        row_ct.addWidget(QLabel("~"))
        self._spn_contrast_max = self._factor_spin(_DEFAULTS.contrast_max)
        row_ct.addWidget(self._spn_contrast_max)
        row_ct.addStretch()
        root.addLayout(row_ct)

        # -- Postprocess section --
        root.addWidget(self._separator("Postprocess"))

        self._chk_clip_bbox = QCheckBox("Clip bbox to image")
        self._chk_clip_bbox.setChecked(_DEFAULTS.clip_bbox)
        root.addWidget(self._chk_clip_bbox)

        row_pp = QHBoxLayout()
        row_pp.addWidget(QLabel("Min area:"))
        self._spn_min_area = QDoubleSpinBox()
        self._spn_min_area.setRange(0, 1_000_000)
        self._spn_min_area.setDecimals(0)
        self._spn_min_area.setValue(_DEFAULTS.min_area)
        self._spn_min_area.setSuffix(" px\u00b2")
        row_pp.addWidget(self._spn_min_area)
        row_pp.addSpacing(8)
        row_pp.addWidget(QLabel("Min w:"))
        self._spn_min_w = QDoubleSpinBox()
        self._spn_min_w.setRange(0, 10_000)
        self._spn_min_w.setDecimals(0)
        self._spn_min_w.setValue(_DEFAULTS.min_w)
        self._spn_min_w.setSuffix(" px")
        row_pp.addWidget(self._spn_min_w)
        row_pp.addSpacing(8)
        row_pp.addWidget(QLabel("Min h:"))
        self._spn_min_h = QDoubleSpinBox()
        self._spn_min_h.setRange(0, 10_000)
        self._spn_min_h.setDecimals(0)
        self._spn_min_h.setValue(_DEFAULTS.min_h)
        self._spn_min_h.setSuffix(" px")
        row_pp.addWidget(self._spn_min_h)
        row_pp.addStretch()
        root.addLayout(row_pp)

        self._chk_drop_invalid = QCheckBox("Drop invalid after transform")
        self._chk_drop_invalid.setChecked(_DEFAULTS.drop_invalid)
        root.addWidget(self._chk_drop_invalid)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def to_settings(self) -> AugSettings:
        """Read widget values into an :class:`AugSettings`."""
        seed_text = self._txt_seed.text().strip()
        seed: int | None = None
        if seed_text:
            try:
                seed = int(seed_text)
            except ValueError:
                seed = None

        return AugSettings(
            enabled=self.isChecked(),
            seed=seed,
            repeat=self._spn_repeat.value(),
            # Geometry
            flip_h_enabled=self._chk_flip_h.isChecked(),
            flip_h_p=self._spn_flip_h_p.value(),
            rotate_enabled=self._chk_rotate.isChecked(),
            rotate_p=self._spn_rotate_p.value(),
            rotate_deg_min=self._spn_rot_min.value(),
            rotate_deg_max=self._spn_rot_max.value(),
            scale_enabled=self._chk_scale.isChecked(),
            scale_p=self._spn_scale_p.value(),
            scale_min=self._spn_scale_min.value(),
            scale_max=self._spn_scale_max.value(),
            # Photometric
            brightness_enabled=self._chk_brightness.isChecked(),
            brightness_p=self._spn_brightness_p.value(),
            brightness_delta=self._spn_brightness_delta.value(),
            contrast_enabled=self._chk_contrast.isChecked(),
            contrast_p=self._spn_contrast_p.value(),
            contrast_min=self._spn_contrast_min.value(),
            contrast_max=self._spn_contrast_max.value(),
            # Postprocess
            clip_bbox=self._chk_clip_bbox.isChecked(),
            min_area=self._spn_min_area.value(),
            min_w=self._spn_min_w.value(),
            min_h=self._spn_min_h.value(),
            drop_invalid=self._chk_drop_invalid.isChecked(),
        )

    def reset_defaults(self) -> None:
        """Reset all widgets to :data:`_DEFAULTS`."""
        d = _DEFAULTS
        self.setChecked(d.enabled)
        self._txt_seed.clear()
        self._spn_repeat.setValue(d.repeat)

        self._chk_flip_h.setChecked(d.flip_h_enabled)
        self._spn_flip_h_p.setValue(d.flip_h_p)
        self._chk_rotate.setChecked(d.rotate_enabled)
        self._spn_rotate_p.setValue(d.rotate_p)
        self._spn_rot_min.setValue(d.rotate_deg_min)
        self._spn_rot_max.setValue(d.rotate_deg_max)
        self._chk_scale.setChecked(d.scale_enabled)
        self._spn_scale_p.setValue(d.scale_p)
        self._spn_scale_min.setValue(d.scale_min)
        self._spn_scale_max.setValue(d.scale_max)

        self._chk_brightness.setChecked(d.brightness_enabled)
        self._spn_brightness_p.setValue(d.brightness_p)
        self._spn_brightness_delta.setValue(d.brightness_delta)
        self._chk_contrast.setChecked(d.contrast_enabled)
        self._spn_contrast_p.setValue(d.contrast_p)
        self._spn_contrast_min.setValue(d.contrast_min)
        self._spn_contrast_max.setValue(d.contrast_max)

        self._chk_clip_bbox.setChecked(d.clip_bbox)
        self._spn_min_area.setValue(d.min_area)
        self._spn_min_w.setValue(d.min_w)
        self._spn_min_h.setValue(d.min_h)
        self._chk_drop_invalid.setChecked(d.drop_invalid)

    # ------------------------------------------------------------------
    # Widget helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _prob_spin(default: float) -> QDoubleSpinBox:
        """Create a probability spin box [0.0, 1.0]."""
        s = QDoubleSpinBox()
        s.setRange(0.0, 1.0)
        s.setSingleStep(0.05)
        s.setDecimals(2)
        s.setValue(default)
        s.setMaximumWidth(70)
        return s

    @staticmethod
    def _deg_spin(default: float) -> QDoubleSpinBox:
        """Create a degree spin box."""
        s = QDoubleSpinBox()
        s.setRange(-180.0, 180.0)
        s.setSingleStep(1.0)
        s.setDecimals(1)
        s.setValue(default)
        s.setSuffix("\u00b0")
        s.setMaximumWidth(80)
        return s

    @staticmethod
    def _factor_spin(default: float) -> QDoubleSpinBox:
        """Create a general factor spin box."""
        s = QDoubleSpinBox()
        s.setRange(0.0, 10.0)
        s.setSingleStep(0.05)
        s.setDecimals(2)
        s.setValue(default)
        s.setMaximumWidth(70)
        return s

    @staticmethod
    def _separator(text: str) -> QLabel:
        """Create a styled section label."""
        lbl = QLabel(f"--- {text} ---")
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setStyleSheet("color: gray; font-size: 10px; margin-top: 4px;")
        return lbl
