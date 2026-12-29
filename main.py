"""Application entry point for NovaMart Mini Mart POS & Inventory Management System."""

from __future__ import annotations

import sys
import traceback

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox

from config.database import db
from logic.login_logic import LoginDialog
from logic.main_window_logic import MainWindow
from logic.widgets.db_config_dialog import DbConfigDialog
from services.branding_service import branding_service


def _install_exception_hook() -> None:
    def _handle_exc(exc_type, exc_value, exc_tb):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        msg = "".join(traceback.format_exception_only(exc_type, exc_value)).strip()
        QMessageBox.critical(
            None,
            "Unexpected Error",
            f"An unexpected error occurred and was safely caught:\n\n{msg}",
        )

    sys.excepthook = _handle_exc


def _ensure_database_connection() -> bool:
    ok, err = db.test_connection()
    if ok:
        return True
    reply = QMessageBox.question(
        None,
        "Database Connection Required",
        f"Could not connect to MySQL:\n{err}\n\nWould you like to configure your .env database credentials now?",
    )
    if reply != QMessageBox.StandardButton.Yes:
        return False
    dlg = DbConfigDialog()
    return dlg.exec() == QDialog.DialogCode.Accepted


def main() -> int:
    app = QApplication(sys.argv)
    # Disable legacy native Windows combo/menu roll-out animation so custom popups open cleanly
    app.setEffectEnabled(Qt.UIEffect.UI_AnimateCombo, False)
    app.setEffectEnabled(Qt.UIEffect.UI_AnimateMenu, False)
    app.setApplicationName(branding_service.get_effective_app_name())
    app.setStyleSheet(branding_service.build_stylesheet())
    _install_exception_hook()

    _ensure_database_connection()

    while True:
        app.setStyleSheet(branding_service.build_stylesheet())
        login = LoginDialog()
        if login.exec() != QDialog.DialogCode.Accepted or login.authenticated_user is None:
            return 0

        user = login.authenticated_user
        should_relogin = {"flag": False}
        window = MainWindow(user)
        window.logout_requested.connect(lambda: should_relogin.__setitem__("flag", True))
        window.show()
        app.exec()

        if not should_relogin["flag"]:
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
