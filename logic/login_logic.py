"""Login dialog controller."""

from __future__ import annotations

from typing import Any

from PyQt6 import uic
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QDialog, QLineEdit, QMessageBox

from config.database import DatabaseError
from config.settings import BASE_DIR, UI_DIR
from logic.widgets.db_config_dialog import DbConfigDialog
from models.user import User
from services.auth_service import AuthError, AuthService
from services.branding_service import branding_service


class LoginDialog(QDialog):
    def __init__(self, parent: Any = None) -> None:
        super().__init__(parent)
        uic.loadUi(str(UI_DIR / "login.ui"), self)
        self.auth_service = AuthService()
        self.authenticated_user: User | None = None

        self.lblWelcomeBack.setProperty("role", "pageHeading")
        self.lblSignInSub.setProperty("role", "pageSubtitle")
        self.lblDemoHint.setProperty("role", "pageSubtitle")
        self.btnLogin.setProperty("variant", "primary")
        self.lblError.setStyleSheet("color: #DC2626; font-weight: 600; background: transparent;")
        self.lblError.setVisible(False)

        self._apply_branding()

        self.chkShowPassword.toggled.connect(self._toggle_password)
        self.btnLogin.clicked.connect(self._handle_login)
        self.txtPassword.returnPressed.connect(self._handle_login)
        self.txtUsername.returnPressed.connect(lambda: self.txtPassword.setFocus())
        self.btnDbConfig.clicked.connect(self._open_db_config)

        self.txtUsername.setFocus()

    def _apply_branding(self) -> None:
        store = branding_service.get_store_branding()
        app_name = store.get("app_name", "NovaMart POS")
        tagline = store.get("tagline", "")
        self.setWindowTitle(f"Sign In — {app_name}")
        self.loginBrandTitle.setText(app_name)
        if tagline:
            self.loginBrandTagline.setText(tagline)

        logo_rel = store.get("logo_path", "")
        if logo_rel and (BASE_DIR / logo_rel).exists():
            pix = QPixmap(str(BASE_DIR / logo_rel)).scaled(
                44, 44, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            self.brandMonogram.setPixmap(pix)
        else:
            initials = "".join(w[0].upper() for w in app_name.split()[:2]) or "PM"
            self.brandMonogram.setText(initials)

    def _toggle_password(self, checked: bool) -> None:
        self.txtPassword.setEchoMode(
            QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        )

    def _open_db_config(self) -> None:
        dlg = DbConfigDialog(self)
        dlg.exec()

    def _handle_login(self) -> None:
        self.lblError.setVisible(False)
        username = self.txtUsername.text().strip()
        password = self.txtPassword.text()
        try:
            user = self.auth_service.authenticate(username, password)
        except AuthError as exc:
            self.lblError.setText(str(exc))
            self.lblError.setVisible(True)
            self.txtPassword.selectAll()
            self.txtPassword.setFocus()
            return
        except DatabaseError as exc:
            QMessageBox.critical(
                self,
                "Database Connection Error",
                f"{exc}\n\nClick 'Database Settings' to update your .env MySQL credentials.",
            )
            return

        self.authenticated_user = user
        self.accept()
