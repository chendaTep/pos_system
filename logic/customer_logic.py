"""Customer management and purchase history page controller."""

from __future__ import annotations

from typing import Any

from PyQt6 import uic
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from config.settings import UI_DIR
from logic.widgets.receipt_dialog import ReceiptDialog
from models.customer import Customer
from models.user import User
from services.branding_service import branding_service
from services.customer_service import CustomerService
from services.sale_service import SaleService


class CustomerDialog(QDialog):
    def __init__(self, customer: Customer | None = None, parent: Any = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit Customer" if customer else "Register Customer")
        self.resize(430, 230)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        form = QFormLayout()
        self.txt_name = QLineEdit(customer.customer_name if customer else "", self)
        self.txt_phone = QLineEdit(customer.phone if customer else "", self)
        self.txt_address = QLineEdit(customer.address if customer else "", self)
        form.addRow("Customer Name *:", self.txt_name)
        form.addRow("Phone:", self.txt_phone)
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
        if not self.txt_name.text().strip():
            QMessageBox.warning(self, "Validation", "Customer name is required.")
            return
        self.accept()


class PurchaseHistoryDialog(QDialog):
    def __init__(self, customer: Customer, user: User, parent: Any = None) -> None:
        super().__init__(parent)
        self.user = user
        self.sale_service = SaleService()
        self.customer_service = CustomerService()
        self.setWindowTitle(f"Purchase History — {customer.customer_name}")
        self.resize(740, 440)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)

        lbl = QLabel(
            f"{customer.customer_name}  |  Phone: {customer.phone or 'N/A'}  |  "
            f"Orders: {customer.total_orders}  |  Total Spent: ${customer.total_spent:,.2f}",
            self,
        )
        lbl.setProperty("role", "sectionTitle")
        layout.addWidget(lbl)

        hint = QLabel("Double-click any invoice row to inspect or print the full receipt.", self)
        hint.setProperty("role", "pageSubtitle")
        layout.addWidget(hint)

        self.tbl = QTableWidget(self)
        self.tbl.setColumnCount(7)
        self.tbl.setHorizontalHeaderLabels(
            ["Invoice No", "Date", "Cashier", "Items", "Subtotal", "Discount", "Total"]
        )
        self.tbl.setAlternatingRowColors(True)
        self.tbl.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tbl.verticalHeader().setVisible(False)
        hdr = self.tbl.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.tbl.cellDoubleClicked.connect(self._open_receipt)
        layout.addWidget(self.tbl)

        history = self.customer_service.get_purchase_history(customer.customer_id)
        currency = branding_service.get_store_branding().get("currency_symbol", "$")
        self.tbl.setRowCount(len(history))
        for r, h in enumerate(history):
            inv = QTableWidgetItem(h["invoice_no"])
            inv.setData(Qt.ItemDataRole.UserRole, int(h["sale_id"]))
            self.tbl.setItem(r, 0, inv)
            dt = h["sale_date"].strftime("%Y-%m-%d %H:%M") if hasattr(h["sale_date"], "strftime") else str(h["sale_date"])
            self.tbl.setItem(r, 1, QTableWidgetItem(dt))
            self.tbl.setItem(r, 2, QTableWidgetItem(h["cashier_name"]))
            self.tbl.setItem(r, 3, QTableWidgetItem(str(h["item_count"])))
            self.tbl.setItem(r, 4, QTableWidgetItem(f"{currency}{float(h['subtotal']):.2f}"))
            self.tbl.setItem(r, 5, QTableWidgetItem(f"{currency}{float(h['discount']):.2f}"))
            self.tbl.setItem(r, 6, QTableWidgetItem(f"{currency}{float(h['total']):.2f}"))
            self.tbl.setRowHeight(r, 32)

        btn_close = QPushButton("Close", self)
        btn_close.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(btn_close)
        layout.addLayout(row)

    def _open_receipt(self, row: int, _col: int) -> None:
        item = self.tbl.item(row, 0)
        if not item:
            return
        sale = self.sale_service.get_sale_by_id(int(item.data(Qt.ItemDataRole.UserRole)))
        if sale:
            ReceiptDialog(sale, user_id=self.user.user_id, parent=self).exec()


class CustomersPage(QWidget):
    def __init__(self, user: User, parent: Any = None) -> None:
        super().__init__(parent)
        uic.loadUi(str(UI_DIR / "customers.ui"), self)
        self.user = user
        self.service = CustomerService()
        self._items: list[Customer] = []

        self.lblPageTitle.setProperty("role", "pageHeading")
        self.lblPageSub.setProperty("role", "pageSubtitle")
        self.filterCard.setProperty("card", True)
        self.tableCard.setProperty("card", True)
        self.btnAdd.setProperty("variant", "primary")
        self.btnEdit.setProperty("variant", "secondary")
        self.btnHistory.setProperty("variant", "outlinePrimary")
        self.btnDelete.setProperty("variant", "danger")
        self.btnDelete.setVisible(self.user.is_admin)

        self.tblCustomers.setColumnCount(6)
        self.tblCustomers.setHorizontalHeaderLabels(
            ["ID", "Customer Name", "Phone", "Address", "Orders", "Total Spent"]
        )
        hdr = self.tblCustomers.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.tblCustomers.verticalHeader().setVisible(False)

        self.txtSearch.textChanged.connect(self.refresh_data)
        self.btnRefresh.clicked.connect(self.refresh_data)
        self.btnAdd.clicked.connect(self._add)
        self.btnEdit.clicked.connect(self._edit)
        self.btnHistory.clicked.connect(self._history)
        self.btnDelete.clicked.connect(self._delete)
        self.tblCustomers.cellDoubleClicked.connect(lambda _r, _c: self._history())

    def refresh_data(self) -> None:
        currency = branding_service.get_store_branding().get("currency_symbol", "$")
        try:
            self._items = self.service.list_customers(self.txtSearch.text())
        except Exception as exc:
            QMessageBox.critical(self, "Load Error", str(exc))
            return

        self.tblCustomers.setRowCount(len(self._items))
        for r, c in enumerate(self._items):
            self.tblCustomers.setItem(r, 0, QTableWidgetItem(str(c.customer_id)))
            self.tblCustomers.setItem(r, 1, QTableWidgetItem(c.customer_name))
            self.tblCustomers.setItem(r, 2, QTableWidgetItem(c.phone))
            self.tblCustomers.setItem(r, 3, QTableWidgetItem(c.address))
            self.tblCustomers.setItem(r, 4, QTableWidgetItem(str(c.total_orders)))
            spent = QTableWidgetItem(f"{currency}{c.total_spent:,.2f}")
            spent.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tblCustomers.setItem(r, 5, spent)
            self.tblCustomers.setRowHeight(r, 34)

    def _selected(self) -> Customer | None:
        row = self.tblCustomers.currentRow()
        return self._items[row] if 0 <= row < len(self._items) else None

    def _add(self) -> None:
        dlg = CustomerDialog(parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            try:
                self.service.create_customer(
                    dlg.txt_name.text(), dlg.txt_phone.text(), dlg.txt_address.text()
                )
                self.refresh_data()
            except Exception as exc:
                QMessageBox.warning(self, "Error", str(exc))

    def _edit(self) -> None:
        item = self._selected()
        if not item:
            QMessageBox.information(self, "Select Customer", "Please select a customer to edit.")
            return
        dlg = CustomerDialog(item, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            try:
                self.service.update_customer(
                    item.customer_id, dlg.txt_name.text(), dlg.txt_phone.text(), dlg.txt_address.text()
                )
                self.refresh_data()
            except Exception as exc:
                QMessageBox.warning(self, "Error", str(exc))

    def _history(self) -> None:
        item = self._selected()
        if not item:
            QMessageBox.information(self, "Select Customer", "Please select a customer to view purchase history.")
            return
        PurchaseHistoryDialog(item, self.user, parent=self).exec()

    def _delete(self) -> None:
        item = self._selected()
        if not item:
            QMessageBox.information(self, "Select Customer", "Please select a customer to delete.")
            return
        if QMessageBox.question(self, "Confirm Delete", f"Delete customer '{item.customer_name}'?") != QMessageBox.StandardButton.Yes:
            return
        try:
            self.service.delete_customer(self.user, item.customer_id)
            self.refresh_data()
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Delete", str(exc))
