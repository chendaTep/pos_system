"""White-label Brand Studio & System Settings page controller."""

from __future__ import annotations

from typing import Any

from PyQt6 import uic
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QColorDialog, QFileDialog, QMessageBox, QWidget

from config.database import db
from config.settings import DatabaseConfig, UI_DIR, load_db_config, save_db_config
from logic.widgets.smooth_combo import enhance_all_combos
from logic.widgets.theme_picker import ThemeSwatchPicker
from models.user import User
from services.branding_service import THEME_PRESETS, branding_service


class SettingsPage(QWidget):
    def __init__(self, user: User, parent: Any = None) -> None:
        super().__init__(parent)
        uic.loadUi(str(UI_DIR / "settings.ui"), self)
        self.user = user

        self._style_widgets()
        self._populate_presets()
        self._connect_signals()
        enhance_all_combos(self)

    def _style_widgets(self) -> None:
        self.lblPageTitle.setProperty("role", "pageHeading")
        self.lblPageSub.setProperty("role", "pageSubtitle")
        self.lblBrandSection.setProperty("role", "sectionTitle")
        self.lblThemeSection.setProperty("role", "sectionTitle")
        self.lblDbSection.setProperty("role", "sectionTitle")

        self.brandCard.setProperty("card", True)
        self.themeCard.setProperty("card", True)
        self.dbCard.setProperty("card", True)

        self.btnSaveBranding.setProperty("variant", "primary")
        self.btnApplyTheme.setProperty("variant", "primary")
        self.btnSaveDb.setProperty("variant", "secondary")
        self.btnTestDb.setProperty("variant", "outlinePrimary")

    def _populate_presets(self) -> None:
        # Keep cmbPreset hidden for .ui compatibility and show visual clickable Swatch Cards instead
        self.cmbPreset.clear()
        for pid, preset in THEME_PRESETS.items():
            self.cmbPreset.addItem(preset.name, pid)
        self.cmbPreset.addItem("Custom Colors", "custom")
        self.cmbPreset.setVisible(False)
        self.tl1.setText("Theme Presets")

        self.theme_picker = ThemeSwatchPicker(columns=3, parent=self)
        self.theme_picker.preset_selected.connect(self._on_swatch_selected)
        self.themeForm.replaceWidget(self.cmbPreset, self.theme_picker)

    def _connect_signals(self) -> None:
        self.btnBrowseLogo.clicked.connect(self._browse_logo)
        self.btnClearLogo.clicked.connect(lambda: self.txtLogoPath.clear())
        self.btnSaveBranding.clicked.connect(self._save_branding)

        self.cmbThemeTarget.currentIndexChanged.connect(self._load_theme_fields)
        self.cmbPreset.currentIndexChanged.connect(self._on_preset_selected)
        self.btnPickSidebar.clicked.connect(lambda: self._pick_color(self.txtSidebarColor))
        self.btnPickPrimary.clicked.connect(lambda: self._pick_color(self.txtPrimaryColor))
        self.btnPickSecondary.clicked.connect(lambda: self._pick_color(self.txtSecondaryColor))
        for edit in (self.txtSidebarColor, self.txtPrimaryColor, self.txtSecondaryColor):
            edit.textChanged.connect(self._update_preview_strip)
        self.btnApplyTheme.clicked.connect(self._apply_theme)
        self.btnResetUserTheme.clicked.connect(self._reset_user_theme)

        self.btnTestDb.clicked.connect(self._test_db)
        self.btnSaveDb.clicked.connect(self._save_db)

    def refresh_data(self) -> None:
        store = branding_service.get_store_branding()
        self.txtStoreName.setText(store.get("app_name", "NovaMart POS"))
        self.txtTagline.setText(store.get("tagline", ""))
        self.txtStorePhone.setText(store.get("store_phone", ""))
        self.txtStoreAddress.setText(store.get("store_address", ""))
        self.txtReceiptFooter.setText(store.get("receipt_footer", ""))
        self.txtCurrency.setText(store.get("currency_symbol", "$"))
        self.spnLowStock.setValue(int(store.get("low_stock_threshold", 10)))
        self.txtLogoPath.setText(store.get("logo_path", ""))

        self._load_theme_fields()

        cfg = load_db_config()
        self.txtDbHost.setText(cfg.host)
        self.spnDbPort.setValue(cfg.port)
        self.txtDbUser.setText(cfg.user)
        self.txtDbPassword.setText(cfg.password)
        self.txtDbName.setText(cfg.database)

    def _is_personal_target(self) -> bool:
        return self.cmbThemeTarget.currentIndex() == 1

    def _load_theme_fields(self) -> None:
        if self._is_personal_target():
            t = branding_service.get_user_profile(self.user.user_id)
            self.btnResetUserTheme.setVisible(True)
        else:
            t = branding_service.get_store_branding()["theme"]
            self.btnResetUserTheme.setVisible(False)

        self.cmbPreset.blockSignals(True)
        idx = self.cmbPreset.findData(t.get("preset_id", "midnight_teal"))
        self.cmbPreset.setCurrentIndex(idx if idx >= 0 else self.cmbPreset.count() - 1)
        self.cmbPreset.blockSignals(False)
        self.theme_picker.set_selected(t.get("preset_id", "midnight_teal"))

        self.cmbMode.setCurrentIndex(1 if t.get("mode") == "dark" else 0)
        self.txtSidebarColor.setText(t.get("sidebar_bg", "#111827"))
        self.txtPrimaryColor.setText(t.get("primary", "#0D9488"))
        self.txtSecondaryColor.setText(t.get("secondary", "#4F46E5"))
        self._update_preview_strip()

    def _on_swatch_selected(self, pid: str) -> None:
        idx = self.cmbPreset.findData(pid)
        if idx >= 0:
            self.cmbPreset.blockSignals(True)
            self.cmbPreset.setCurrentIndex(idx)
            self.cmbPreset.blockSignals(False)
        self._on_preset_selected()

    def _on_preset_selected(self) -> None:
        pid = self.cmbPreset.currentData()
        preset = THEME_PRESETS.get(pid)
        if preset:
            self.txtSidebarColor.setText(preset.sidebar_bg)
            self.txtPrimaryColor.setText(preset.primary)
            self.txtSecondaryColor.setText(preset.secondary)
            self.cmbMode.setCurrentIndex(1 if preset.mode == "dark" else 0)
        self._update_preview_strip()

    def _pick_color(self, edit: Any) -> None:
        chosen = QColorDialog.getColor(QColor(edit.text().strip() or "#0D9488"), self, "Pick Theme Color")
        if chosen.isValid():
            edit.setText(chosen.name().upper())
            custom_idx = self.cmbPreset.findData("custom")
            if custom_idx >= 0:
                self.cmbPreset.blockSignals(True)
                self.cmbPreset.setCurrentIndex(custom_idx)
                self.cmbPreset.blockSignals(False)
            self.theme_picker.set_selected("custom")

    def _update_preview_strip(self) -> None:
        sb = self.txtSidebarColor.text().strip() or "#111827"
        pr = self.txtPrimaryColor.text().strip() or "#0D9488"
        sc = self.txtSecondaryColor.text().strip() or "#4F46E5"
        self.lblColorPreviewStrip.setStyleSheet(
            f"background: qlineargradient(x1:0, y1:0, x2:1, y2:0, "
            f"stop:0 {sb}, stop:0.5 {pr}, stop:1 {sc}); "
            f"color:#FFFFFF; font-weight:700; border-radius:10px; padding:6px;"
        )

    def _browse_logo(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose Store Logo", "", "Images (*.png *.jpg *.jpeg *.svg *.webp)"
        )
        if path:
            try:
                rel = branding_service.save_logo_image(path)
                self.txtLogoPath.setText(rel)
            except Exception as exc:
                QMessageBox.warning(self, "Logo Error", str(exc))

    def _save_branding(self) -> None:
        name = self.txtStoreName.text().strip()
        if not name:
            QMessageBox.warning(self, "Validation", "POS / Store Name cannot be empty.")
            return
        branding_service.save_store_branding(
            {
                "app_name": name,
                "tagline": self.txtTagline.text().strip(),
                "store_phone": self.txtStorePhone.text().strip(),
                "store_address": self.txtStoreAddress.text().strip(),
                "receipt_footer": self.txtReceiptFooter.text().strip(),
                "currency_symbol": self.txtCurrency.text().strip() or "$",
                "low_stock_threshold": int(self.spnLowStock.value()),
                "logo_path": self.txtLogoPath.text().strip(),
            }
        )
        QMessageBox.information(self, "Saved", f"Store branding updated live to '{name}'.")

    def _apply_theme(self) -> None:
        theme_payload = {
            "preset_id": self.cmbPreset.currentData() or "custom",
            "sidebar_bg": self.txtSidebarColor.text().strip() or "#111827",
            "primary": self.txtPrimaryColor.text().strip() or "#0D9488",
            "secondary": self.txtSecondaryColor.text().strip() or "#4F46E5",
            "mode": "dark" if self.cmbMode.currentIndex() == 1 else "light",
        }
        if self._is_personal_target():
            branding_service.save_user_profile(
                self.user.user_id,
                {"use_store_default": False, **theme_payload},
            )
            QMessageBox.information(self, "Personal Theme Applied", "Your personal color theme is now live.")
        else:
            branding_service.save_store_branding({"theme": theme_payload})
            QMessageBox.information(self, "Store Theme Applied", "The store default theme has been updated live.")

    def _reset_user_theme(self) -> None:
        branding_service.save_user_profile(self.user.user_id, {"use_store_default": True})
        self._load_theme_fields()
        QMessageBox.information(self, "Reset", "Your personal profile now inherits the Store Default theme.")

    def _db_cfg(self) -> DatabaseConfig:
        return DatabaseConfig(
            host=self.txtDbHost.text().strip() or "127.0.0.1",
            port=int(self.spnDbPort.value()),
            user=self.txtDbUser.text().strip() or "root",
            password=self.txtDbPassword.text(),
            database=self.txtDbName.text().strip() or "minimart_db",
        )

    def _test_db(self) -> None:
        ok, msg = db.test_connection(self._db_cfg())
        if ok:
            QMessageBox.information(self, "Connection OK", msg)
        else:
            QMessageBox.critical(self, "Connection Failed", msg)

    def _save_db(self) -> None:
        cfg = self._db_cfg()
        ok, msg = db.test_connection(cfg)
        if not ok:
            if QMessageBox.question(self, "Save Anyway?", f"Test failed:\n{msg}\n\nSave to .env anyway?") != QMessageBox.StandardButton.Yes:
                return
        save_db_config(cfg)
        QMessageBox.information(self, "Saved", "Database settings saved to .env.")
