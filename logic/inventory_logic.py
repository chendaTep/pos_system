"""Inventory management (Stock-In, Stock-Out, low-stock alerts, movement history) controller."""

from __future__ import annotations

from typing import Any

from PyQt6 import uic
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from config.settings import UI_DIR
from logic.widgets.smooth_combo import enhance_all_combos
from models.product import Product
from models.user import User
from services.branding_service import branding_service
from services.product_service import ProductService
from services.stock_service import InsufficientStockError, StockService


class StockAdjustDialog(QDialog):
    def __init__(
        self,
        mode: str,  # "IN" or "OUT"
        products: list[Product],
        selected_product_id: int | None = None,
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        self.mode = mode
        self.setWindowTitle("Receive Stock (Stock In)" if mode == "IN" else "Record Stock Out")
        self.resize(450, 240)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        heading = QLabel(
            "Receive Stock from Supplier (Stock In)" if mode == "IN" else "Deduct / Adjust Stock (Stock Out)",
            self,
        )
        heading.setProperty("role", "sectionTitle")
        layout.addWidget(heading)

        form = QFormLayout()
        self.cmb_product = QComboBox(self)
        for p in products:
            self.cmb_product.addItem(f"{p.product_name} [{p.barcode}] — Current: {p.stock_qty}", p.product_id)
        if selected_product_id is not None:
            idx = self.cmb_product.findData(selected_product_id)
            if idx >= 0:
                self.cmb_product.setCurrentIndex(idx)

        self.spn_qty = QSpinBox(self)
        self.spn_qty.setRange(1, 100000)
        self.spn_qty.setValue(10 if mode == "IN" else 1)

        self.txt_ref = QLineEdit(self)
        self.txt_ref.setPlaceholderText(
            "e.g. PO-2026-001 / Supplier Delivery" if mode == "IN" else "e.g. Damaged / Expired / Audit"
        )

        form.addRow("Product *:", self.cmb_product)
        form.addRow("Quantity *:", self.spn_qty)
        form.addRow("Reference / Reason:", self.txt_ref)
        layout.addLayout(form)

        row = QHBoxLayout()
        row.addStretch()
        btn_cancel = QPushButton("Cancel", self)
        btn_cancel.clicked.connect(self.reject)
        btn_save = QPushButton("Confirm Stock In" if mode == "IN" else "Confirm Stock Out", self)
        btn_save.setProperty("variant", "primary" if mode == "IN" else "warning")
        btn_save.clicked.connect(self.accept)
        row.addWidget(btn_cancel)
        row.addWidget(btn_save)
        layout.addLayout(row)
        enhance_all_combos(self)


class InventoryPage(QWidget):
    def __init__(self, user: User, parent: Any = None) -> None:
        super().__init__(parent)
        uic.loadUi(str(UI_DIR / "inventory.ui"), self)
        self.user = user
        self.product_service = ProductService()
        self.stock_service = StockService()
        self._products: list[Product] = []

        self.lblPageTitle.setProperty("role", "pageHeading")
        self.lblPageSub.setProperty("role", "pageSubtitle")
        self.btnStockIn.setProperty("variant", "primary")
        self.btnStockOut.setProperty("variant", "warning")

        if not self.user.is_admin:
            self.btnStockIn.setVisible(False)
            self.btnStockOut.setVisible(False)
            self.lblPageSub.setText("Read-only stock levels, low-stock alerts, and movement audit log.")

        self.tblStockLevels.setColumnCount(7)
        self.tblStockLevels.setHorizontalHeaderLabels(
            ["Barcode", "Product Name", "Category", "Supplier", "Cost", "Stock Qty", "Status"]
        )
        hdr = self.tblStockLevels.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(6, QHeaderView.ResizeMode.Fixed)
        self.tblStockLevels.setColumnWidth(6, 114)
        self.tblStockLevels.verticalHeader().setVisible(False)

        self.tblMovements.setColumnCount(7)
        self.tblMovements.setHorizontalHeaderLabels(
            ["ID", "Date / Time", "Barcode", "Product", "Type", "Qty", "User / Reference"]
        )
        mhdr = self.tblMovements.horizontalHeader()
        mhdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        mhdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        mhdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        mhdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        mhdr.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.tblMovements.setColumnWidth(4, 76)
        mhdr.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        mhdr.setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        self.tblMovements.verticalHeader().setVisible(False)

        self.txtSearchStock.textChanged.connect(self._load_stock_levels)
        self.chkOnlyLowStock.toggled.connect(self._load_stock_levels)
        self.txtSearchHistory.textChanged.connect(self._load_movements)
        self.cmbTxTypeFilter.currentIndexChanged.connect(self._load_movements)
        self.btnRefresh.clicked.connect(self.refresh_data)
        self.btnStockIn.clicked.connect(lambda: self._open_adjust("IN"))
        self.btnStockOut.clicked.connect(lambda: self._open_adjust("OUT"))

    def refresh_data(self) -> None:
        self._load_stock_levels()
        self._load_movements()

    def _load_stock_levels(self) -> None:
        store = branding_service.get_store_branding()
        currency = store.get("currency_symbol", "$")
        threshold = int(store.get("low_stock_threshold", 10))
        try:
            all_products = self.product_service.list_products(search=self.txtSearchStock.text())
            low_all = self.stock_service.list_low_stock(threshold=threshold)
        except Exception as exc:
            QMessageBox.critical(self, "Load Error", str(exc))
            return

        if low_all:
            self.lowStockBanner.setVisible(True)
            self.lowStockBannerLabel.setText(
                f"Low-Stock Warning: {len(low_all)} product(s) have {threshold} or fewer units in stock."
            )
        else:
            self.lowStockBanner.setVisible(False)

        self._products = (
            [p for p in all_products if p.stock_qty <= threshold]
            if self.chkOnlyLowStock.isChecked()
            else all_products
        )

        self.tblStockLevels.clearContents()
        self.tblStockLevels.setRowCount(0)
        self.tblStockLevels.setRowCount(len(self._products))
        for r, p in enumerate(self._products):
            bc = QTableWidgetItem(p.barcode)
            bc.setData(Qt.ItemDataRole.UserRole, p.product_id)
            self.tblStockLevels.setItem(r, 0, bc)
            self.tblStockLevels.setItem(r, 1, QTableWidgetItem(p.product_name))
            self.tblStockLevels.setItem(r, 2, QTableWidgetItem(p.category_name))
            self.tblStockLevels.setItem(r, 3, QTableWidgetItem(p.supplier_name))
            self.tblStockLevels.setItem(r, 4, QTableWidgetItem(f"{currency}{p.cost_price:.2f}"))
            qty_item = QTableWidgetItem(str(p.stock_qty))
            qty_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tblStockLevels.setItem(r, 5, qty_item)

            pill = QLabel("Out of Stock" if p.stock_qty == 0 else ("Low Stock" if p.stock_qty <= threshold else "In Stock"))
            pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
            pill.setProperty(
                "role",
                "pillDanger" if p.stock_qty == 0 else ("pillWarning" if p.stock_qty <= threshold else "pillSuccess"),
            )
            self.tblStockLevels.setCellWidget(r, 6, pill)
            self.tblStockLevels.setRowHeight(r, 36)

    def _load_movements(self) -> None:
        tx_filter = self.cmbTxTypeFilter.currentText()
        tx_type = tx_filter if tx_filter in ("IN", "OUT") else "ALL"
        try:
            moves = self.stock_service.list_transactions(
                search=self.txtSearchHistory.text(),
                tx_type=tx_type,
                limit=200,
            )
        except Exception as exc:
            QMessageBox.critical(self, "Load Error", str(exc))
            return

        self.tblMovements.clearContents()
        self.tblMovements.setRowCount(0)
        self.tblMovements.setRowCount(len(moves))
        for r, m in enumerate(moves):
            dt = m.transaction_date.strftime("%Y-%m-%d %H:%M") if hasattr(m.transaction_date, "strftime") else str(m.transaction_date)
            self.tblMovements.setItem(r, 0, QTableWidgetItem(str(m.stock_id)))
            self.tblMovements.setItem(r, 1, QTableWidgetItem(dt))
            self.tblMovements.setItem(r, 2, QTableWidgetItem(m.barcode))
            self.tblMovements.setItem(r, 3, QTableWidgetItem(m.product_name))

            pill = QLabel(m.transaction_type)
            pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
            pill.setProperty("role", "pillSuccess" if m.transaction_type == "IN" else "pillDanger")
            self.tblMovements.setCellWidget(r, 4, pill)

            sign = "+" if m.transaction_type == "IN" else "-"
            self.tblMovements.setItem(r, 5, QTableWidgetItem(f"{sign}{m.quantity}"))
            self.tblMovements.setItem(r, 6, QTableWidgetItem(f"{m.username} · {m.reference}"))
            self.tblMovements.setRowHeight(r, 34)

    def _open_adjust(self, mode: str) -> None:
        all_products = self.product_service.list_products()
        if not all_products:
            QMessageBox.information(self, "No Products", "Add products first before recording stock movements.")
            return
        selected_id = None
        row = self.tblStockLevels.currentRow()
        if 0 <= row < len(self._products):
            selected_id = self._products[row].product_id

        dlg = StockAdjustDialog(mode, all_products, selected_product_id=selected_id, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        pid = int(dlg.cmb_product.currentData())
        qty = int(dlg.spn_qty.value())
        ref = dlg.txt_ref.text().strip()
        try:
            if mode == "IN":
                new_qty = self.stock_service.record_stock_in(self.user, pid, qty, ref)
                QMessageBox.information(self, "Stock Updated", f"Stock-In recorded successfully. New stock: {new_qty}.")
            else:
                new_qty = self.stock_service.record_stock_out(self.user, pid, qty, ref)
                QMessageBox.information(self, "Stock Updated", f"Stock-Out recorded successfully. Remaining stock: {new_qty}.")
            self.refresh_data()
        except InsufficientStockError as exc:
            QMessageBox.warning(self, "Insufficient Stock", str(exc))
        except Exception as exc:
            QMessageBox.critical(self, "Stock Error", str(exc))
