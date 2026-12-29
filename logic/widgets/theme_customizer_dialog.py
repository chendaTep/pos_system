"""Quick Per-User Theme & Brand Name Customizer dialog (available to all users)."""

from __future__ import annotations

from typing import Any

from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from models.user import User
from services.auth_service import AuthService
from services.branding_service import THEME_PRESETS, branding_service


class ThemeCustomizerDialog(QDialog):
    """Lets any logged-in user personalize their own POS color scheme, display name, and header title live."""

    def __init__(self, user: User, parent: Any = None) -> None:
        super().__init__(parent)
        self.user = user
        self.auth_service = AuthService()
        self.setWindowTitle(f"Personalize POS — {user.full_name} ({user.role})")
        self.resize(500, 440)

        profile = branding_service.get_user_profile(user.user_id)
        store = branding_service.get_store_branding()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(12)

        heading = QLabel("Personalize Your POS Workspace", self)
        heading.setProperty("role", "pageHeading")
        layout.addWidget(heading)

        sub = QLabel(
            f"Changes apply immediately to your account ({user.username}) and are saved per user.",
            self,
        )
        sub.setProperty("role", "pageSubtitle")
        sub.setWordWrap(True)
        layout.addWidget(sub)

        form = QFormLayout()
        form.setVerticalSpacing(10)

        self.txt_display_name = QLineEdit(user.full_name, self)
        self.txt_custom_pos_name = QLineEdit(profile.get("custom_app_name", ""), self)
        self.txt_custom_pos_name.setPlaceholderText(f"Leave blank to use store name ({store['app_name']})")

        self.cmb_preset = QComboBox(self)
        for pid, preset in THEME_PRESETS.items():
            self.cmb_preset.addItem(preset.name, pid)
        self.cmb_preset.addItem("Custom Colors", "custom")

        self.cmb_mode = QComboBox(self)
        self.cmb_mode.addItem("Light Mode", "light")
        self.cmb_mode.addItem("Dark Mode", "dark")

        self.txt_sidebar = QLineEdit(profile["sidebar_bg"], self)
        self.txt_primary = QLineEdit(profile["primary"], self)
        self.txt_secondary = QLineEdit(profile["secondary"], self)

        form.addRow("Your Display Name:", self.txt_display_name)
        form.addRow("POS Header Name:", self.txt_custom_pos_name)
        form.addRow("Theme Preset:", self.cmb_preset)
        form.addRow("Surface Mode:", self.cmb_mode)
        form.addRow("Sidebar Color:", self._color_picker_row(self.txt_sidebar))
        form.addRow("Primary Accent:", self._color_picker_row(self.txt_primary))
        form.addRow("Secondary Accent:", self._color_picker_row(self.txt_secondary))
        layout.addLayout(form)

        self.lbl_preview = QLabel("Live Color Preview — Sidebar · Primary · Secondary", self)
        self.lbl_preview.setMinimumHeight(40)
        layout.addWidget(self.lbl_preview)

        # Initialize selections
        preset_idx = self.cmb_preset.findData(profile.get("preset_id", "midnight_teal"))
        self.cmb_preset.setCurrentIndex(preset_idx if preset_idx >= 0 else self.cmb_preset.count() - 1)
        mode_idx = self.cmb_mode.findData(profile.get("mode", "light"))
        self.cmb_mode.setCurrentIndex(mode_idx if mode_idx >= 0 else 0)

        self.cmb_preset.currentIndexChanged.connect(self._on_preset_changed)
        for edit in (self.txt_sidebar, self.txt_primary, self.txt_secondary):
            edit.textChanged.connect(self._update_preview)
        self._update_preview()

        btn_row = QHBoxLayout()
        btn_reset = QPushButton("Reset to Store Default", self)
        btn_reset.clicked.connect(self._reset_to_store)
        btn_apply = QPushButton("Save && Apply Live", self)
        btn_apply.setProperty("variant", "primary")
        btn_apply.clicked.connect(self._apply)
        btn_cancel = QPushButton("Close", self)
        btn_cancel.clicked.connect(self.reject)

        btn_row.addWidget(btn_reset)
        btn_row.addStretch()
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_apply)
        layout.addLayout(btn_row)

    def _color_picker_row(self, target_edit: QLineEdit) -> QHBoxLayout:
        row = QHBoxLayout()
        row.addWidget(target_edit)
        btn = QPushButton("Pick", self)
        btn.clicked.connect(lambda: self._pick_color(target_edit))
        row.addWidget(btn)
        return row

    def _pick_color(self, target_edit: QLineEdit) -> None:
        initial = QColor(target_edit.text().strip() or "#0D9488")
        chosen = QColorDialog.getColor(initial, self, "Select Color")
        if chosen.isValid():
            target_edit.setText(chosen.name().upper())
            custom_idx = self.cmb_preset.findData("custom")
            if custom_idx >= 0:
                self.cmb_preset.blockSignals(True)
                self.cmb_preset.setCurrentIndex(custom_idx)
                self.cmb_preset.blockSignals(False)

    def _on_preset_changed(self) -> None:
        pid = self.cmb_preset.currentData()
        preset = THEME_PRESETS.get(pid)
        if preset:
            self.txt_sidebar.setText(preset.sidebar_bg)
            self.txt_primary.setText(preset.primary)
            self.txt_secondary.setText(preset.secondary)
            mode_idx = self.cmb_mode.findData(preset.mode)
            if mode_idx >= 0:
                self.cmb_mode.setCurrentIndex(mode_idx)
        self._update_preview()

    def _update_preview(self) -> None:
        sb = self.txt_sidebar.text().strip() or "#111827"
        pr = self.txt_primary.text().strip() or "#0D9488"
        sc = self.txt_secondary.text().strip() or "#4F46E5"
        self.lbl_preview.setStyleSheet(
            f"background: qlineargradient(x1:0, y1:0, x2:1, y2:0, "
            f"stop:0 {sb}, stop:0.5 {pr}, stop:1 {sc}); "
            f"color: #FFFFFF; font-weight: 700; border-radius: 10px; padding: 8px 14px;"
        )

    def _reset_to_store(self) -> None:
        branding_service.save_user_profile(
            self.user.user_id,
            {"use_store_default": True, "custom_app_name": ""},
        )
        QMessageBox.information(self, "Theme Reset", "Your workspace now inherits the Store Default theme & name.")
        self.accept()

    def _apply(self) -> None:
        new_name = self.txt_display_name.text().strip()
        if not new_name:
            QMessageBox.warning(self, "Validation", "Display name cannot be empty.")
            return
        try:
            self.auth_service.update_own_display_name(self.user, new_name)
        except Exception as exc:
            QMessageBox.critical(self, "Database Error", str(exc))
            return

        branding_service.save_user_profile(
            self.user.user_id,
            {
                "use_store_default": False,
                "custom_app_name": self.txt_custom_pos_name.text().strip(),
                "preset_id": self.cmb_preset.currentData() or "custom",
                "sidebar_bg": self.txt_sidebar.text().strip() or "#111827",
                "primary": self.txt_primary.text().strip() or "#0D9488",
                "secondary": self.txt_secondary.text().strip() or "#4F46E5",
                "mode": self.cmb_mode.currentData() or "light",
            },
        )
        self.accept()
