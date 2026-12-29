"""Startup / fallback MySQL connection configuration dialog (.env)."""

from __future__ import annotations

from typing import Any

from PyQt6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from config.database import db
from config.settings import DatabaseConfig, load_db_config, save_db_config


class DbConfigDialog(QDialog):
    def __init__(self, parent: Any = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("MySQL Database Connection (.env)")
        self.resize(440, 300)

        cfg = load_db_config()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        title = QLabel("Configure MySQL Connection", self)
        title.setProperty("role", "sectionTitle")
        layout.addWidget(title)

        sub = QLabel("Credentials are stored locally in .env and never hardcoded in source code.", self)
        sub.setProperty("role", "pageSubtitle")
        sub.setWordWrap(True)
        layout.addWidget(sub)

        form = QFormLayout()
        self.txt_host = QLineEdit(cfg.host, self)
        self.spn_port = QSpinBox(self)
        self.spn_port.setRange(1, 65535)
        self.spn_port.setValue(cfg.port)
        self.txt_user = QLineEdit(cfg.user, self)
        self.txt_pass = QLineEdit(cfg.password, self)
        self.txt_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.txt_db = QLineEdit(cfg.database, self)

        form.addRow("Host:", self.txt_host)
        form.addRow("Port:", self.spn_port)
        form.addRow("Username:", self.txt_user)
        form.addRow("Password:", self.txt_pass)
        form.addRow("Database:", self.txt_db)
        layout.addLayout(form)

        row = QHBoxLayout()
        btn_test = QPushButton("Test Connection", self)
        btn_test.clicked.connect(self._test)
        btn_save = QPushButton("Save && Apply", self)
        btn_save.setProperty("variant", "primary")
        btn_save.clicked.connect(self._save)
        btn_cancel = QPushButton("Cancel", self)
        btn_cancel.clicked.connect(self.reject)

        row.addWidget(btn_test)
        row.addStretch()
        row.addWidget(btn_cancel)
        row.addWidget(btn_save)
        layout.addLayout(row)

    def _current_cfg(self) -> DatabaseConfig:
        return DatabaseConfig(
            host=self.txt_host.text().strip() or "127.0.0.1",
            port=int(self.spn_port.value()),
            user=self.txt_user.text().strip() or "root",
            password=self.txt_pass.text(),
            database=self.txt_db.text().strip() or "minimart_db",
        )

    def _test(self) -> None:
        ok, msg = db.test_connection(self._current_cfg())
        if ok:
            QMessageBox.information(self, "Connection Successful", msg)
        else:
            QMessageBox.critical(self, "Connection Failed", msg)

    def _save(self) -> None:
        cfg = self._current_cfg()
        ok, msg = db.test_connection(cfg)
        if not ok:
            ans = QMessageBox.question(
                self,
                "Save Anyway?",
                f"Connection test failed:\n{msg}\n\nSave these settings to .env anyway?",
            )
            if ans != QMessageBox.StandardButton.Yes:
                return
        save_db_config(cfg)
        self.accept()
