"""Admin-only user management page controller."""

from __future__ import annotations

from typing import Any

from PyQt6 import uic
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from config.settings import UI_DIR
from logic.widgets.smooth_combo import enhance_all_combos
from models.user import User
from services.auth_service import AuthService


class UserDialog(QDialog):
    def __init__(self, target_user: User | None = None, parent: Any = None) -> None:
        super().__init__(parent)
        self.target_user = target_user
        self.setWindowTitle("Edit User" if target_user else "Create New User")
        self.resize(430, 290)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        form = QFormLayout()
        self.txt_username = QLineEdit(target_user.username if target_user else "", self)
        self.txt_username.setReadOnly(target_user is not None)
        self.txt_fullname = QLineEdit(target_user.full_name if target_user else "", self)
        self.cmb_role = QComboBox(self)
        self.cmb_role.addItems(["Admin", "Cashier"])
        if target_user:
            self.cmb_role.setCurrentText(target_user.role)

        self.txt_password = QLineEdit(self)
        self.txt_password.setEchoMode(QLineEdit.EchoMode.Password)
        self.txt_password.setPlaceholderText(
            "Leave blank to keep existing password" if target_user else "Minimum 4 characters"
        )
        self.chk_active = QCheckBox("Account Active", self)
        self.chk_active.setChecked(target_user.is_active if target_user else True)

        form.addRow("Username *:", self.txt_username)
        form.addRow("Full Name *:", self.txt_fullname)
        form.addRow("Role *:", self.cmb_role)
        form.addRow("Password:" if target_user else "Password *:", self.txt_password)
        form.addRow("Status:", self.chk_active)
        layout.addLayout(form)

        row = QHBoxLayout()
        row.addStretch()
        btn_cancel = QPushButton("Cancel", self)
        btn_cancel.clicked.connect(self.reject)
        btn_save = QPushButton("Save User", self)
        btn_save.setProperty("variant", "primary")
        btn_save.clicked.connect(self._validate)
        row.addWidget(btn_cancel)
        row.addWidget(btn_save)
        layout.addLayout(row)
        enhance_all_combos(self)

    def _validate(self) -> None:
        if not self.txt_username.text().strip():
            QMessageBox.warning(self, "Validation", "Username is required.")
            return
        if not self.txt_fullname.text().strip():
            QMessageBox.warning(self, "Validation", "Full name is required.")
            return
        if self.target_user is None and len(self.txt_password.text()) < 4:
            QMessageBox.warning(self, "Validation", "Password must be at least 4 characters.")
            return
        self.accept()


class UsersPage(QWidget):
    def __init__(self, user: User, parent: Any = None) -> None:
        super().__init__(parent)
        uic.loadUi(str(UI_DIR / "users.ui"), self)
        self.user = user
        self.auth_service = AuthService()
        self._users: list[User] = []

        self.lblPageTitle.setProperty("role", "pageHeading")
        self.lblPageSub.setProperty("role", "pageSubtitle")
        self.filterCard.setProperty("card", True)
        self.tableCard.setProperty("card", True)
        self.btnAddUser.setProperty("variant", "primary")
        self.btnEditUser.setProperty("variant", "secondary")
        self.btnToggleActive.setProperty("variant", "warning")

        self.tblUsers.setColumnCount(5)
        self.tblUsers.setHorizontalHeaderLabels(["ID", "Username", "Full Name", "Role", "Status"])
        hdr = self.tblUsers.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.tblUsers.setColumnWidth(3, 100)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.tblUsers.setColumnWidth(4, 100)
        self.tblUsers.verticalHeader().setVisible(False)

        self.txtSearch.textChanged.connect(self.refresh_data)
        self.btnRefresh.clicked.connect(self.refresh_data)
        self.btnAddUser.clicked.connect(self._add_user)
        self.btnEditUser.clicked.connect(self._edit_user)
        self.btnToggleActive.clicked.connect(self._toggle_active)
        self.tblUsers.cellDoubleClicked.connect(lambda _r, _c: self._edit_user())

    def refresh_data(self) -> None:
        if not self.user.is_admin:
            return
        try:
            self._users = self.auth_service.list_users(self.user, self.txtSearch.text())
        except Exception as exc:
            QMessageBox.critical(self, "Load Error", str(exc))
            return

        self.tblUsers.clearContents()
        self.tblUsers.setRowCount(0)
        self.tblUsers.setRowCount(len(self._users))
        for r, u in enumerate(self._users):
            self.tblUsers.setItem(r, 0, QTableWidgetItem(str(u.user_id)))
            self.tblUsers.setItem(r, 1, QTableWidgetItem(u.username))
            self.tblUsers.setItem(r, 2, QTableWidgetItem(u.full_name))

            role_pill = QLabel(u.role)
            role_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
            role_pill.setProperty("role", "pillPrimary" if u.is_admin else "pillWarning")
            self.tblUsers.setCellWidget(r, 3, role_pill)

            status_pill = QLabel("Active" if u.is_active else "Inactive")
            status_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
            status_pill.setProperty("role", "pillSuccess" if u.is_active else "pillDanger")
            self.tblUsers.setCellWidget(r, 4, status_pill)
            self.tblUsers.setRowHeight(r, 36)

    def _selected(self) -> User | None:
        row = self.tblUsers.currentRow()
        return self._users[row] if 0 <= row < len(self._users) else None

    def _add_user(self) -> None:
        dlg = UserDialog(parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            try:
                self.auth_service.create_user(
                    self.user,
                    username=dlg.txt_username.text(),
                    password=dlg.txt_password.text(),
                    full_name=dlg.txt_fullname.text(),
                    role=dlg.cmb_role.currentText(),
                    is_active=dlg.chk_active.isChecked(),
                )
                self.refresh_data()
            except Exception as exc:
                QMessageBox.warning(self, "Cannot Create User", str(exc))

    def _edit_user(self) -> None:
        target = self._selected()
        if not target:
            QMessageBox.information(self, "Select User", "Please select a user to edit.")
            return
        dlg = UserDialog(target, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            try:
                self.auth_service.update_user(
                    self.user,
                    user_id=target.user_id,
                    full_name=dlg.txt_fullname.text(),
                    role=dlg.cmb_role.currentText(),
                    is_active=dlg.chk_active.isChecked(),
                    new_password=dlg.txt_password.text() or None,
                )
                self.refresh_data()
            except Exception as exc:
                QMessageBox.warning(self, "Cannot Update User", str(exc))

    def _toggle_active(self) -> None:
        target = self._selected()
        if not target:
            QMessageBox.information(self, "Select User", "Please select a user.")
            return
        action = "deactivate" if target.is_active else "activate"
        if QMessageBox.question(self, "Confirm", f"Are you sure you want to {action} '{target.username}'?") != QMessageBox.StandardButton.Yes:
            return
        try:
            self.auth_service.set_user_active(self.user, target.user_id, not target.is_active)
            self.refresh_data()
        except Exception as exc:
            QMessageBox.warning(self, "Error", str(exc))
