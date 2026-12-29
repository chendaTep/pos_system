"""Point of Sale (POS) terminal controller with visual Product Card Grid, barcode scan, cart & receipts."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from PyQt6 import uic
from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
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
from logic.widgets.product_card import ProductCardWidget, get_product_pixmap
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
        self._card_widgets: dict[int, ProductCardWidget] = {}
        self._category_chips: dict[int, QPushButton] = {}
        self._selected_category_id: int = 0
        self._last_grid_cols: int = 3

        self._style_widgets()
        self._setup_tables()
        self._connect_signals()

    def _style_widgets(self) -> None:
        self.lblPageTitle.setProperty("role", "pageHeading")
        self.lblPageSub.setProperty("role", "pageSubtitle")
        self.catalogCard.setProperty("card", True)
        self.cartCard.setProperty("card", True)
        self.btnAddBarcode.setProperty("variant", "primary")
        self.btnToggleView.setProperty("variant", "outlinePrimary")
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
        self.tblCatalog.setColumnCount(7)
        self.tblCatalog.setHorizontalHeaderLabels(
            ["Photo", "Barcode", "Product", "Category", "Price", "Stock", "Add"]
        )
        ch = self.tblCatalog.horizontalHeader()
        ch.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.tblCatalog.setColumnWidth(0, 56)
        ch.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        ch.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        ch.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        ch.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        ch.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        ch.setSectionResizeMode(6, QHeaderView.ResizeMode.Fixed)
        self.tblCatalog.setColumnWidth(6, 84)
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
        self.btnAddBarcode.clicked.connect(self._add_by_barcode_or_top)
        self.btnToggleView.clicked.connect(self._toggle_catalog_view)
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

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        new_cols = self._compute_grid_columns()
        if new_cols != self._last_grid_cols and self._catalog:
            self._last_grid_cols = new_cols
            self._render_product_grid()

    def _compute_grid_columns(self) -> int:
        avail = max(self.productGridScroll.viewport().width(), self.catalogCard.width() - 36, 540)
        return max(3, min(5, avail // 174))

    def _toggle_catalog_view(self) -> None:
        is_grid = self.catalogViewStack.currentIndex() == 0
        if is_grid:
            self.catalogViewStack.setCurrentIndex(1)
            self.btnToggleView.setText("Grid View")
            self._render_catalog_table()
        else:
            self.catalogViewStack.setCurrentIndex(0)
            self.btnToggleView.setText("List View")
            self._render_product_grid()

    def _build_category_chips(self) -> None:
        while self.categoryChipsLayout.count():
            item = self.categoryChipsLayout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._category_chips.clear()

        entries: list[tuple[int, str]] = [(0, "All")]
        try:
            for c in self.category_service.list_categories():
                entries.append((c.category_id, c.category_name))
        except Exception as exc:
            QMessageBox.critical(self, "Load Error", str(exc))

        if self._selected_category_id not in {cid for cid, _ in entries}:
            self._selected_category_id = 0

        for cid, label in entries:
            btn = QPushButton(label, self.categoryChipsBar)
            btn.setCheckable(True)
            btn.setChecked(cid == self._selected_category_id)
            btn.setProperty("categoryChip", True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c, cat_id=cid: self._select_category(cat_id))
            self.categoryChipsLayout.addWidget(btn)
            self._category_chips[cid] = btn
        self.categoryChipsLayout.addStretch()

    def _select_category(self, category_id: int) -> None:
        self._selected_category_id = category_id
        for cid, btn in self._category_chips.items():
            btn.setChecked(cid == category_id)
        self._load_catalog()

    def refresh_data(self) -> None:
        self._build_category_chips()

        # Load customers (defaulting to Walk-in Customer)
        cur_cust = self.cmbCustomer.currentData()
        self.cmbCustomer.clear()
        try:
            customers = self.customer_service.list_customers()
            for cust in customers:
                label = (
                    f"{cust.customer_name} ({cust.phone})"
                    if cust.phone and cust.phone != "N/A"
                    else cust.customer_name
                )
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
        try:
            self._catalog = self.product_service.list_products(
                search=self.txtBarcodeSearch.text(),
                category_id=self._selected_category_id if self._selected_category_id else None,
            )
        except Exception as exc:
            QMessageBox.critical(self, "Catalog Error", str(exc))
            return

        if self.catalogViewStack.currentIndex() == 0:
            self._render_product_grid()
        else:
            self._render_catalog_table()

    def _render_product_grid(self) -> None:
        while self.productGridLayout.count():
            item = self.productGridLayout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._card_widgets.clear()

        store = branding_service.get_store_branding()
        currency = store.get("currency_symbol", "$")
        threshold = int(store.get("low_stock_threshold", 10))
        cols = self._compute_grid_columns()
        self._last_grid_cols = cols

        if not self._catalog:
            empty = QLabel("No matching products found.", self.productGridContent)
            empty.setProperty("role", "pageSubtitle")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setMinimumHeight(140)
            self.productGridLayout.addWidget(empty, 0, 0, 1, cols)
            return

        for idx, p in enumerate(self._catalog):
            in_qty = self._cart[p.product_id].quantity if p.product_id in self._cart else 0
            card = ProductCardWidget(
                product=p,
                in_cart_qty=in_qty,
                currency=currency,
                low_stock_threshold=threshold,
                user_id=self.user.user_id,
                parent=self.productGridContent,
            )
            card.add_requested.connect(self._add_to_cart)
            card.remove_requested.connect(lambda prod: self._adjust_qty(prod.product_id, -1))
            r, c = divmod(idx, cols)
            self.productGridLayout.addWidget(card, r, c, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            self._card_widgets[p.product_id] = card

        # Keep cards anchored neatly at top-left
        rows_used = (len(self._catalog) + cols - 1) // cols
        self.productGridLayout.setRowStretch(rows_used, 1)
        self.productGridLayout.setColumnStretch(cols, 1)

    def _render_catalog_table(self) -> None:
        currency = branding_service.get_store_branding().get("currency_symbol", "$")
        self.tblCatalog.clearContents()
        self.tblCatalog.setRowCount(0)
        self.tblCatalog.setRowCount(len(self._catalog))
        for r, p in enumerate(self._catalog):
            thumb = QLabel()
            thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
            thumb.setPixmap(get_product_pixmap(p.image, 38, 38, radius=7, fallback_name=p.product_name))
            self.tblCatalog.setCellWidget(r, 0, thumb)

            self.tblCatalog.setItem(r, 1, QTableWidgetItem(p.barcode))
            self.tblCatalog.setItem(r, 2, QTableWidgetItem(p.product_name))
            self.tblCatalog.setItem(r, 3, QTableWidgetItem(p.category_name))

            pr = QTableWidgetItem(f"{currency}{p.selling_price:.2f}")
            pr.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tblCatalog.setItem(r, 4, pr)

            st = QTableWidgetItem(str(p.stock_qty))
            st.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tblCatalog.setItem(r, 5, st)

            btn_add = QPushButton("+ Add")
            btn_add.setProperty("variant", "primary")
            btn_add.setStyleSheet("padding: 4px 10px; font-size: 12px;")
            btn_add.setEnabled(p.stock_qty > 0)
            btn_add.clicked.connect(lambda _checked, prod=p: self._add_to_cart(prod))
            self.tblCatalog.setCellWidget(r, 6, btn_add)
            self.tblCatalog.setRowHeight(r, 48)

    def _sync_card_badges(self) -> None:
        """Update floating xN badges on product cards instantly without rebuilding the grid."""
        for pid, card in self._card_widgets.items():
            qty = self._cart[pid].quantity if pid in self._cart else 0
            card.set_cart_qty(qty)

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
                image=product.image,
            )
        self._render_cart()
        self._sync_card_badges()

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
        self._sync_card_badges()

    def _remove_item(self, product_id: int) -> None:
        self._cart.pop(product_id, None)
        self._render_cart()
        self._sync_card_badges()

    def _clear_cart(self) -> None:
        self._cart.clear()
        self.spnDiscount.setValue(0.0)
        self.spnPaidAmount.setValue(0.0)
        self._render_cart()
        self._sync_card_badges()

    @staticmethod
    def _svg_icon(svg_markup: str) -> QIcon:
        pix = QPixmap()
        pix.loadFromData(svg_markup.encode("utf-8"), "SVG")
        return QIcon(pix)

    def _render_cart(self) -> None:
        currency = branding_service.get_store_branding().get("currency_symbol", "$")
        tokens = branding_service.get_effective_tokens(self.user.user_id)

        minus_icon = self._svg_icon(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 14 14">'
            f'<path d="M3 7h8" stroke="{tokens.text_primary}" stroke-width="2" stroke-linecap="round"/></svg>'
        )
        plus_icon = self._svg_icon(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 14 14">'
            f'<path d="M7 3v8M3 7h8" stroke="{tokens.primary}" stroke-width="2" stroke-linecap="round"/></svg>'
        )
        remove_icon = self._svg_icon(
            '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 14 14">'
            '<path d="M3.5 3.5l7 7M10.5 3.5l-7 7" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round"/></svg>'
        )

        items = list(self._cart.values())
        self.tblCart.clearContents()
        self.tblCart.setRowCount(0)
        self.tblCart.setRowCount(len(items))
        for r, item in enumerate(items):
            # Product cell: cleanly centered small rounded photo box on the left + product name
            prod_cell = QWidget()
            prod_cell.setObjectName("cartProdCell")
            prod_cell.setStyleSheet("QWidget#cartProdCell { background: transparent; }")
            pl = QHBoxLayout(prod_cell)
            pl.setContentsMargins(8, 0, 6, 0)
            pl.setSpacing(10)
            pl.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)

            lbl_thumb = QLabel(prod_cell)
            lbl_thumb.setFixedSize(34, 34)
            lbl_thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl_thumb.setStyleSheet(
                "background-color: #FFFFFF; border-radius: 7px; border: 1px solid rgba(148,163,184,0.35); padding: 0px;"
            )
            lbl_thumb.setPixmap(
                get_product_pixmap(item.image, 32, 32, radius=6, fallback_name=item.product_name)
            )

            lbl_name = QLabel(item.product_name, prod_cell)
            lbl_name.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
            lbl_name.setStyleSheet("background: transparent; font-weight: 600;")
            lbl_name.setToolTip(item.product_name)

            pl.addWidget(lbl_thumb, 0, Qt.AlignmentFlag.AlignVCenter)
            pl.addWidget(lbl_name, 1, Qt.AlignmentFlag.AlignVCenter)
            self.tblCart.setCellWidget(r, 0, prod_cell)

            pr = QTableWidgetItem(f"{currency}{item.unit_price:.2f}")
            pr.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tblCart.setItem(r, 1, pr)

            # Mathematically centered - qty + buttons using crisp SVG icons
            qty_box = QWidget()
            qty_box.setStyleSheet("background: transparent;")
            ql = QHBoxLayout(qty_box)
            ql.setContentsMargins(4, 2, 4, 2)
            ql.setSpacing(6)
            ql.setAlignment(Qt.AlignmentFlag.AlignCenter)

            btn_dec = QPushButton(qty_box)
            btn_dec.setIcon(minus_icon)
            btn_dec.setIconSize(QSize(12, 12))
            btn_dec.setFixedSize(26, 26)
            btn_dec.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_dec.setStyleSheet("padding: 0px;")
            btn_dec.clicked.connect(lambda _c, pid=item.product_id: self._adjust_qty(pid, -1))

            ql_lbl = QLabel(str(item.quantity), qty_box)
            ql_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ql_lbl.setMinimumWidth(24)
            ql_lbl.setStyleSheet("background: transparent; font-weight: 700;")

            btn_inc = QPushButton(qty_box)
            btn_inc.setIcon(plus_icon)
            btn_inc.setIconSize(QSize(12, 12))
            btn_inc.setFixedSize(26, 26)
            btn_inc.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_inc.setStyleSheet("padding: 0px;")
            btn_inc.clicked.connect(lambda _c, pid=item.product_id: self._adjust_qty(pid, +1))

            ql.addWidget(btn_dec)
            ql.addWidget(ql_lbl)
            ql.addWidget(btn_inc)
            self.tblCart.setCellWidget(r, 2, qty_box)

            lt = QTableWidgetItem(f"{currency}{item.line_total:.2f}")
            lt.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tblCart.setItem(r, 3, lt)

            rm_box = QWidget()
            rm_box.setObjectName("cartRemoveCell")
            rm_box.setStyleSheet("QWidget#cartRemoveCell { background: transparent; }")
            rl = QHBoxLayout(rm_box)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            btn_rm = QPushButton(rm_box)
            btn_rm.setIcon(remove_icon)
            btn_rm.setIconSize(QSize(12, 12))
            btn_rm.setFixedSize(28, 26)
            btn_rm.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_rm.setStyleSheet(
                "QPushButton { background-color: #DC2626; border: none; border-radius: 7px; padding: 0px; }"
                "QPushButton:hover { background-color: #B91C1C; }"
            )
            btn_rm.clicked.connect(lambda _c, pid=item.product_id: self._remove_item(pid))
            rl.addWidget(btn_rm)
            self.tblCart.setCellWidget(r, 4, rm_box)
            self.tblCart.setRowHeight(r, 48)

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
