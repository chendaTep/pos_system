"""Supplier management page controller."""

from __future__ import annotations

from typing import Any

from PyQt6 import uic
from PyQt6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from config.settings import UI_DIR
from models.supplier import Supplier
from models.user import User
from services.supplier_service import SupplierService


class SupplierDialog(QDialog):
    def __init__(self, supplier: Supplier | None = None, parent: Any = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit Supplier" if supplier else "Add Supplier")
        self.resize(450, 260)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        form = QFormLayout()
        self.txt_name = QLineEdit(supplier.supplier_name if supplier else "", self)
        self.txt_phone = QLineEdit(supplier.phone if supplier else "", self)
        self.txt_email = QLineEdit(supplier.email if supplier else "", self)
        self.txt_address = QLineEdit(supplier.address if supplier else "", self)
        form.addRow("Supplier Name *:", self.txt_name)
        form.addRow("Phone *:", self.txt_phone)
        form.addRow("Email:", self.txt_email)
        form.addRow("Address:", self.txt_address)
        layout.addLayout(form)

        row = QHBoxLayout()
        row.addStretch()
        btn_cancel = QPushButton("Cancel", self)
        btn_cancel.clicked.connect(self.reject)
        btn_save = QPushButton("Save", self)
        btn_save.setProperty("variant", "primary")
        btn_save.clicked.connect(self._save)
        row.addWidget(btn_cancel)
        row.addWidget(btn_save)
        layout.addLayout(row)

    def _save(self) -> None:
        if not self.txt_name.text().strip() or not self.txt_phone.text().strip():
            QMessageBox.warning(self, "Validation", "Supplier name and phone are required.")
            return
        self.accept()


class SuppliersPage(QWidget):
    def __init__(self, user: User, parent: Any = None) -> None:
        super().__init__(parent)
        uic.loadUi(str(UI_DIR / "suppliers.ui"), self)
        self.user = user
        self.service = SupplierService()
        self._items: list[Supplier] = []

        self.lblPageTitle.setProperty("role", "pageHeading")
        self.lblPageSub.setProperty("role", "pageSubtitle")
        self.filterCard.setProperty("card", True)
        self.tableCard.setProperty("card", True)
        self.btnAdd.setProperty("variant", "primary")
        self.btnEdit.setProperty("variant", "secondary")
        self.btnDelete.setProperty("variant", "danger")

        self.tblSuppliers.setColumnCount(6)
        self.tblSuppliers.setHorizontalHeaderLabels(
            ["ID", "Supplier Name", "Phone", "Email", "Address", "Products"]
        )
        hdr = self.tblSuppliers.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.tblSuppliers.verticalHeader().setVisible(False)

        self.txtSearch.textChanged.connect(self.refresh_data)
        self.btnRefresh.clicked.connect(self.refresh_data)
        self.btnAdd.clicked.connect(self._add)
        self.btnEdit.clicked.connect(self._edit)
        self.btnDelete.clicked.connect(self._delete)
        self.tblSuppliers.cellDoubleClicked.connect(lambda _r, _c: self._edit())

    def refresh_data(self) -> None:
        try:
            self._items = self.service.list_suppliers(self.txtSearch.text())
        except Exception as exc:
            QMessageBox.critical(self, "Load Error", str(exc))
            return

        self.tblSuppliers.setRowCount(len(self._items))
        for r, s in enumerate(self._items):
            self.tblSuppliers.setItem(r, 0, QTableWidgetItem(str(s.supplier_id)))
            self.tblSuppliers.setItem(r, 1, QTableWidgetItem(s.supplier_name))
            self.tblSuppliers.setItem(r, 2, QTableWidgetItem(s.phone))
            self.tblSuppliers.setItem(r, 3, QTableWidgetItem(s.email))
            self.tblSuppliers.setItem(r, 4, QTableWidgetItem(s.address))
            self.tblSuppliers.setItem(r, 5, QTableWidgetItem(str(s.product_count)))
            self.tblSuppliers.setRowHeight(r, 34)

    def _selected(self) -> Supplier | None:
        row = self.tblSuppliers.currentRow()
        return self._items[row] if 0 <= row < len(self._items) else None

    def _add(self) -> None:
        dlg = SupplierDialog(parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            try:
                self.service.create_supplier(
                    self.user,
                    dlg.txt_name.text(),
                    dlg.txt_phone.text(),
                    dlg.txt_email.text(),
                    dlg.txt_address.text(),
                )
                self.refresh_data()
            except Exception as exc:
                QMessageBox.warning(self, "Error", str(exc))

    def _edit(self) -> None:
        item = self._selected()
        if not item:
            QMessageBox.information(self, "Select Supplier", "Please select a supplier to edit.")
            return
        dlg = SupplierDialog(item, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            try:
                self.service.update_supplier(
                    self.user,
                    item.supplier_id,
                    dlg.txt_name.text(),
                    dlg.txt_phone.text(),
                    dlg.txt_email.text(),
                    dlg.txt_address.text(),
                )
                self.refresh_data()
            except Exception as exc:
                QMessageBox.warning(self, "Error", str(exc))

    def _delete(self) -> None:
        item = self._selected()
        if not item:
            QMessageBox.information(self, "Select Supplier", "Please select a supplier to delete.")
            return
        if QMessageBox.question(self, "Confirm Delete", f"Delete supplier '{item.supplier_name}'?") != QMessageBox.StandardButton.Yes:
            return
        try:
            self.service.delete_supplier(self.user, item.supplier_id)
            self.refresh_data()
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Delete", str(exc))
