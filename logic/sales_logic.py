"""Point of Sale (POS) terminal controller with barcode scan, cart, checkout & receipts."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from PyQt6 import uic
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from config.settings import UI_DIR
from logic.customer_logic import CustomerDialog
from logic.widgets.receipt_dialog import ReceiptDialog
from models.product import Product
from models.sale import CartItem
from models.user import User
from services.branding_service import branding_service
from services.category_service import CategoryService
from services.customer_service import CustomerService
from services.product_service import ProductService
from services.sale_service import SaleService
from services.stock_service import InsufficientStockError


class RecentInvoicesDialog(QDialog):
    def __init__(self, user: User, parent: Any = None) -> None:
        super().__init__(parent)
        self.user = user
        self.sale_service = SaleService()
        self.setWindowTitle("Recent Sales Invoices")
        self.resize(760, 440)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        self.tbl = QTableWidget(self)
        self.tbl.setColumnCount(7)
        self.tbl.setHorizontalHeaderLabels(
            ["Invoice No", "Date", "Customer", "Cashier", "Subtotal", "Discount", "Total"]
        )
        self.tbl.setAlternatingRowColors(True)
        self.tbl.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tbl.verticalHeader().setVisible(False)
        hdr = self.tbl.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.tbl.cellDoubleClicked.connect(self._open_receipt)
        layout.addWidget(self.tbl)

        rows = self.sale_service.list_recent_sales(limit=50)
        currency = branding_service.get_store_branding().get("currency_symbol", "$")
        self.tbl.setRowCount(len(rows))
        for r, s in enumerate(rows):
            inv = QTableWidgetItem(s["invoice_no"])
            inv.setData(Qt.ItemDataRole.UserRole, int(s["sale_id"]))
            self.tbl.setItem(r, 0, inv)
            dt = s["sale_date"].strftime("%Y-%m-%d %H:%M") if hasattr(s["sale_date"], "strftime") else str(s["sale_date"])
            self.tbl.setItem(r, 1, QTableWidgetItem(dt))
            self.tbl.setItem(r, 2, QTableWidgetItem(s["customer_name"]))
            self.tbl.setItem(r, 3, QTableWidgetItem(s["cashier_name"]))
            self.tbl.setItem(r, 4, QTableWidgetItem(f"{currency}{float(s['subtotal']):.2f}"))
            self.tbl.setItem(r, 5, QTableWidgetItem(f"{currency}{float(s['discount']):.2f}"))
            self.tbl.setItem(r, 6, QTableWidgetItem(f"{currency}{float(s['total']):.2f}"))
            self.tbl.setRowHeight(r, 32)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_view = QPushButton("View Selected Receipt", self)
        btn_view.setProperty("variant", "primary")
        btn_view.clicked.connect(lambda: self._open_receipt(self.tbl.currentRow(), 0))
        btn_close = QPushButton("Close", self)
        btn_close.clicked.connect(self.accept)
        btn_row.addWidget(btn_view)
        btn_row.addWidget(btn_close)
        layout.addLayout(btn_row)

    def _open_receipt(self, row: int, _col: int) -> None:
        if row < 0:
            return
        item = self.tbl.item(row, 0)
        if not item:
            return
        sale = self.sale_service.get_sale_by_id(int(item.data(Qt.ItemDataRole.UserRole)))
        if sale:
            ReceiptDialog(sale, user_id=self.user.user_id, parent=self).exec()


class SalesPage(QWidget):
    def __init__(self, user: User, parent: Any = None) -> None:
        super().__init__(parent)
        uic.loadUi(str(UI_DIR / "sales.ui"), self)
        self.user = user
        self.product_service = ProductService()
        self.category_service = CategoryService()
        self.customer_service = CustomerService()
        self.sale_service = SaleService()

        self._catalog: list[Product] = []
        self._cart: dict[int, CartItem] = {}

        self._style_widgets()
        self._setup_tables()
        self._connect_signals()

    def _style_widgets(self) -> None:
        self.lblPageTitle.setProperty("role", "pageHeading")
        self.lblPageSub.setProperty("role", "pageSubtitle")
        self.catalogCard.setProperty("card", True)
        self.cartCard.setProperty("card", True)
        self.btnAddBarcode.setProperty("variant", "primary")
        self.btnCompleteSale.setProperty("variant", "primary")
        self.btnQuickCustomer.setProperty("variant", "outlinePrimary")
        self.btnRecentInvoices.setProperty("variant", "secondary")
        self.btnClearCart.setProperty("variant", "danger")

        self.spnDiscount.setSingleStep(1.0)
        self.spnDiscount.setToolTip(
            "Click + to add 1, − to subtract 1, or type any amount. "
            "Use the dropdown next to it to switch between $ Fixed and % Percent."
        )
        self.spnPaidAmount.setSingleStep(1.0)
        self.spnPaidAmount.setToolTip(
            "Click + to add $1, − to subtract $1, or type the amount paid. "
            "Quick cash buttons are below."
        )

    def _setup_tables(self) -> None:
        self.tblCatalog.setColumnCount(6)
        self.tblCatalog.setHorizontalHeaderLabels(
            ["Barcode", "Product", "Category", "Price", "Stock", "Add"]
        )
        ch = self.tblCatalog.horizontalHeader()
        ch.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        ch.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        ch.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        ch.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        ch.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        ch.setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)
        self.tblCatalog.setColumnWidth(5, 88)
        self.tblCatalog.verticalHeader().setVisible(False)

        self.tblCart.setColumnCount(5)
        self.tblCart.setHorizontalHeaderLabels(["Product", "Price", "Qty", "Total", "Remove"])
        kh = self.tblCart.horizontalHeader()
        kh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        kh.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        kh.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.tblCart.setColumnWidth(2, 114)
        kh.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        kh.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.tblCart.setColumnWidth(4, 68)
        self.tblCart.verticalHeader().setVisible(False)

    def _connect_signals(self) -> None:
        self.txtBarcodeSearch.textChanged.connect(self._load_catalog)
        self.txtBarcodeSearch.returnPressed.connect(self._add_by_barcode_or_top)
        self.cmbPosCategory.currentIndexChanged.connect(self._load_catalog)
        self.btnAddBarcode.clicked.connect(self._add_by_barcode_or_top)
        self.tblCatalog.cellDoubleClicked.connect(self._on_catalog_double_click)

        self.btnQuickCustomer.clicked.connect(self._quick_add_customer)
        self.btnClearCart.clicked.connect(self._clear_cart)
        self.btnRecentInvoices.clicked.connect(lambda: RecentInvoicesDialog(self.user, self).exec())

        self.spnDiscount.valueChanged.connect(self._recalculate_totals)
        self.cmbDiscountMode.currentIndexChanged.connect(self._recalculate_totals)
        self.spnPaidAmount.valueChanged.connect(self._recalculate_totals)

        self.btnCashExact.clicked.connect(self._set_exact_cash)
        self.btnCash10.clicked.connect(lambda: self.spnPaidAmount.setValue(10.0))
        self.btnCash20.clicked.connect(lambda: self.spnPaidAmount.setValue(20.0))
        self.btnCash50.clicked.connect(lambda: self.spnPaidAmount.setValue(50.0))
        self.btnCash100.clicked.connect(lambda: self.spnPaidAmount.setValue(100.0))

        self.btnCompleteSale.clicked.connect(self._complete_sale)

    def refresh_data(self) -> None:
        # Load categories
        cur_cat = self.cmbPosCategory.currentData()
        self.cmbPosCategory.blockSignals(True)
        self.cmbPosCategory.clear()
        self.cmbPosCategory.addItem("All Categories", 0)
        try:
            for c in self.category_service.list_categories():
                self.cmbPosCategory.addItem(c.category_name, c.category_id)
        except Exception as exc:
            QMessageBox.critical(self, "Load Error", str(exc))
        idx = self.cmbPosCategory.findData(cur_cat)
        self.cmbPosCategory.setCurrentIndex(idx if idx >= 0 else 0)
        self.cmbPosCategory.blockSignals(False)

        # Load customers (defaulting to Walk-in Customer)
        cur_cust = self.cmbCustomer.currentData()
        self.cmbCustomer.clear()
        try:
            customers = self.customer_service.list_customers()
            for cust in customers:
                label = f"{cust.customer_name} ({cust.phone})" if cust.phone and cust.phone != "N/A" else cust.customer_name
                self.cmbCustomer.addItem(label, cust.customer_id)
            if cur_cust:
                ci = self.cmbCustomer.findData(cur_cust)
                if ci >= 0:
                    self.cmbCustomer.setCurrentIndex(ci)
        except Exception as exc:
            QMessageBox.critical(self, "Load Error", str(exc))

        self._load_catalog()
        self._render_cart()

    def _load_catalog(self) -> None:
        currency = branding_service.get_store_branding().get("currency_symbol", "$")
        cat_id = self.cmbPosCategory.currentData()
        try:
            self._catalog = self.product_service.list_products(
                search=self.txtBarcodeSearch.text(),
                category_id=cat_id if cat_id else None,
            )
        except Exception as exc:
            QMessageBox.critical(self, "Catalog Error", str(exc))
            return

        self.tblCatalog.clearContents()
        self.tblCatalog.setRowCount(0)
        self.tblCatalog.setRowCount(len(self._catalog))
        for r, p in enumerate(self._catalog):
            self.tblCatalog.setItem(r, 0, QTableWidgetItem(p.barcode))
            self.tblCatalog.setItem(r, 1, QTableWidgetItem(p.product_name))
            self.tblCatalog.setItem(r, 2, QTableWidgetItem(p.category_name))

            pr = QTableWidgetItem(f"{currency}{p.selling_price:.2f}")
            pr.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tblCatalog.setItem(r, 3, pr)

            st = QTableWidgetItem(str(p.stock_qty))
            st.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tblCatalog.setItem(r, 4, st)

            btn_add = QPushButton("+ Add")
            btn_add.setProperty("variant", "primary")
            btn_add.setStyleSheet("padding: 4px 10px; font-size: 12px;")
            btn_add.setEnabled(p.stock_qty > 0)
            btn_add.clicked.connect(lambda _checked, prod=p: self._add_to_cart(prod))
            self.tblCatalog.setCellWidget(r, 5, btn_add)
            self.tblCatalog.setRowHeight(r, 38)

    def _on_catalog_double_click(self, row: int, _col: int) -> None:
        if 0 <= row < len(self._catalog):
            self._add_to_cart(self._catalog[row])

    def _add_by_barcode_or_top(self) -> None:
        query = self.txtBarcodeSearch.text().strip()
        if not query:
            return
        prod = self.product_service.get_by_barcode(query)
        if prod:
            self._add_to_cart(prod)
            self.txtBarcodeSearch.clear()
            self.txtBarcodeSearch.setFocus()
            return
        if len(self._catalog) == 1:
            self._add_to_cart(self._catalog[0])
            self.txtBarcodeSearch.clear()
            self.txtBarcodeSearch.setFocus()
            return
        if self._catalog:
            self._add_to_cart(self._catalog[0])
        else:
            QMessageBox.warning(self, "Not Found", f"No product matched '{query}'.")

    def _add_to_cart(self, product: Product) -> None:
        if product.stock_qty <= 0:
            QMessageBox.warning(self, "Out of Stock", f"'{product.product_name}' is currently out of stock.")
            return

        existing = self._cart.get(product.product_id)
        if existing:
            if existing.quantity + 1 > product.stock_qty:
                QMessageBox.warning(
                    self,
                    "Insufficient Stock",
                    f"Only {product.stock_qty} unit(s) of '{product.product_name}' are available in stock.",
                )
                return
            existing.quantity += 1
            existing.available_stock = product.stock_qty
        else:
            self._cart[product.product_id] = CartItem(
                product_id=product.product_id,
                barcode=product.barcode,
                product_name=product.product_name,
                unit_price=product.selling_price,
                unit_cost=product.cost_price,
                available_stock=product.stock_qty,
                quantity=1,
            )
        self._render_cart()

    def _adjust_qty(self, product_id: int, delta: int) -> None:
        item = self._cart.get(product_id)
        if not item:
            return
        new_qty = item.quantity + delta
        if new_qty <= 0:
            del self._cart[product_id]
        elif new_qty > item.available_stock:
            QMessageBox.warning(
                self,
                "Insufficient Stock",
                f"Only {item.available_stock} unit(s) of '{item.product_name}' are available.",
            )
            return
        else:
            item.quantity = new_qty
        self._render_cart()

    def _remove_item(self, product_id: int) -> None:
        self._cart.pop(product_id, None)
        self._render_cart()

    def _clear_cart(self) -> None:
        self._cart.clear()
        self.spnDiscount.setValue(0.0)
        self.spnPaidAmount.setValue(0.0)
        self._render_cart()

    def _render_cart(self) -> None:
        currency = branding_service.get_store_branding().get("currency_symbol", "$")
        items = list(self._cart.values())
        self.tblCart.clearContents()
        self.tblCart.setRowCount(0)
        self.tblCart.setRowCount(len(items))
        for r, item in enumerate(items):
            self.tblCart.setItem(r, 0, QTableWidgetItem(item.product_name))
            pr = QTableWidgetItem(f"{currency}{item.unit_price:.2f}")
            pr.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tblCart.setItem(r, 1, pr)

            # Inline - qty + control
            qty_box = QWidget()
            ql = QHBoxLayout(qty_box)
            ql.setContentsMargins(2, 2, 2, 2)
            ql.setSpacing(4)
            btn_dec = QPushButton("-")
            btn_dec.setFixedSize(26, 26)
            btn_dec.setStyleSheet("padding: 0px; font-size: 14px; font-weight: 800;")
            btn_dec.clicked.connect(lambda _c, pid=item.product_id: self._adjust_qty(pid, -1))
            btn_inc = QPushButton("+")
            btn_inc.setFixedSize(26, 26)
            btn_inc.setStyleSheet("padding: 0px; font-size: 14px; font-weight: 800;")
            btn_inc.clicked.connect(lambda _c, pid=item.product_id: self._adjust_qty(pid, +1))
            ql_lbl = QLabel(str(item.quantity))
            ql_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ql_lbl.setMinimumWidth(24)
            ql.addWidget(btn_dec)
            ql.addWidget(ql_lbl)
            ql.addWidget(btn_inc)
            self.tblCart.setCellWidget(r, 2, qty_box)

            lt = QTableWidgetItem(f"{currency}{item.line_total:.2f}")
            lt.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tblCart.setItem(r, 3, lt)

            btn_rm = QPushButton("✕")
            btn_rm.setProperty("variant", "danger")
            btn_rm.setFixedSize(30, 26)
            btn_rm.setStyleSheet("padding: 0px; font-size: 12px; font-weight: 800;")
            btn_rm.clicked.connect(lambda _c, pid=item.product_id: self._remove_item(pid))
            self.tblCart.setCellWidget(r, 4, btn_rm)
            self.tblCart.setRowHeight(r, 38)

        self._recalculate_totals()

    def _discount_mode(self) -> str:
        return "percent" if self.cmbDiscountMode.currentIndex() == 1 else "fixed"

    def _recalculate_totals(self) -> None:
        currency = branding_service.get_store_branding().get("currency_symbol", "$")
        items = list(self._cart.values())
        try:
            subtotal, _disc_amt, grand_total = self.sale_service.calculate_totals(
                items,
                Decimal(str(self.spnDiscount.value())),
                self._discount_mode(),
            )
        except ValueError:
            subtotal = sum((i.line_total for i in items), Decimal("0.00"))
            grand_total = subtotal

        paid = Decimal(str(self.spnPaidAmount.value())).quantize(Decimal("0.01"))
        change = paid - grand_total if paid >= grand_total else Decimal("0.00")

        self.lblSubtotal.setText(f"{currency}{subtotal:,.2f}")
        self.posGrandTotalValue.setText(f"{currency}{grand_total:,.2f}")
        self.posChangeValue.setText(f"{currency}{change:,.2f}")

    def _set_exact_cash(self) -> None:
        items = list(self._cart.values())
        try:
            _, _, grand_total = self.sale_service.calculate_totals(
                items, Decimal(str(self.spnDiscount.value())), self._discount_mode()
            )
            self.spnPaidAmount.setValue(float(grand_total))
        except ValueError:
            pass

    def _quick_add_customer(self) -> None:
        dlg = CustomerDialog(parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            try:
                new_id = self.customer_service.create_customer(
                    dlg.txt_name.text(), dlg.txt_phone.text(), dlg.txt_address.text()
                )
                self.refresh_data()
                idx = self.cmbCustomer.findData(new_id)
                if idx >= 0:
                    self.cmbCustomer.setCurrentIndex(idx)
            except Exception as exc:
                QMessageBox.warning(self, "Error", str(exc))

    def _complete_sale(self) -> None:
        items = list(self._cart.values())
        if not items:
            QMessageBox.warning(self, "Empty Cart", "Please add at least one product to the cart.")
            return
        customer_id = self.cmbCustomer.currentData()
        if not customer_id:
            QMessageBox.warning(self, "Missing Customer", "Please select a customer.")
            return

        try:
            sale = self.sale_service.checkout(
                customer_id=int(customer_id),
                user_id=self.user.user_id,
                items=items,
                discount_value=Decimal(str(self.spnDiscount.value())),
                discount_mode=self._discount_mode(),
                paid_amount=Decimal(str(self.spnPaidAmount.value())),
            )
        except InsufficientStockError as exc:
            QMessageBox.warning(self, "Insufficient Stock", str(exc))
            self._load_catalog()
            return
        except ValueError as exc:
            QMessageBox.warning(self, "Checkout Validation", str(exc))
            return
        except Exception as exc:
            QMessageBox.critical(self, "Transaction Error (Rolled Back)", str(exc))
            return

        self._clear_cart()
        self._load_catalog()
        ReceiptDialog(sale, user_id=self.user.user_id, parent=self).exec()
