"""Product management page and Add/Edit Product dialog controller."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PyQt6 import uic
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QTableWidgetItem,
    QWidget,
)

from config.settings import BASE_DIR, UI_DIR
from logic.widgets.product_card import clear_product_image_cache, get_product_pixmap
from logic.widgets.smooth_combo import enhance_all_combos
from models.product import Product
from models.user import User
from services.branding_service import branding_service
from services.category_service import CategoryService
from services.product_service import DuplicateBarcodeError, ProductService
from services.supplier_service import SupplierService


class ProductDialog(QDialog):
    def __init__(
        self,
        categories: list,
        suppliers: list,
        product: Product | None = None,
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        uic.loadUi(str(UI_DIR / "product_dialog.ui"), self)
        self.product = product

        self.lblDialogTitle.setProperty("role", "sectionTitle")
        self.btnSave.setProperty("variant", "primary")
        self.lblDialogTitle.setText("Edit Product" if product else "Add New Product")

        for c in categories:
            self.cmbCategory.addItem(c.category_name, c.category_id)
        for s in suppliers:
            self.cmbSupplier.addItem(s.supplier_name, s.supplier_id)

        if product:
            self.txtBarcode.setText(product.barcode)
            self.txtProductName.setText(product.product_name)
            cat_i = self.cmbCategory.findData(product.category_id)
            if cat_i >= 0:
                self.cmbCategory.setCurrentIndex(cat_i)
            sup_i = self.cmbSupplier.findData(product.supplier_id)
            if sup_i >= 0:
                self.cmbSupplier.setCurrentIndex(sup_i)
            self.spnCostPrice.setValue(float(product.cost_price))
            self.spnSellingPrice.setValue(float(product.selling_price))
            self.spnStockQty.setValue(int(product.stock_qty))
            self.txtImagePath.setText(product.image or "")
            self._update_preview(product.image or "")

        self.btnBrowseImage.clicked.connect(self._browse_image)
        self.btnCancel.clicked.connect(self.reject)
        self.btnSave.clicked.connect(self._validate_and_accept)
        enhance_all_combos(self)

    def _browse_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Product Image",
            "",
            "Images (*.png *.jpg *.jpeg *.webp *.bmp)",
        )
        if path:
            self.txtImagePath.setText(path)
            self._update_preview(path)

    def _update_preview(self, path_str: str) -> None:
        if not path_str:
            self.lblImagePreview.setPixmap(QPixmap())
            self.lblImagePreview.setText("No product image selected")
            return
        p = Path(path_str)
        if not p.is_absolute():
            p = BASE_DIR / p
        if p.exists():
            pix = QPixmap(str(p)).scaled(
                140, 92, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            self.lblImagePreview.setPixmap(pix)
        else:
            self.lblImagePreview.setText("Image file not found")

    def _validate_and_accept(self) -> None:
        if not self.txtBarcode.text().strip():
            QMessageBox.warning(self, "Validation", "Barcode is required.")
            self.txtBarcode.setFocus()
            return
        if not self.txtProductName.text().strip():
            QMessageBox.warning(self, "Validation", "Product name is required.")
            self.txtProductName.setFocus()
            return
        if self.spnSellingPrice.value() <= 0:
            QMessageBox.warning(self, "Validation", "Selling price must be greater than zero.")
            return
        self.accept()

    def get_values(self) -> dict[str, Any]:
        return {
            "barcode": self.txtBarcode.text().strip(),
            "product_name": self.txtProductName.text().strip(),
            "category_id": self.cmbCategory.currentData(),
            "supplier_id": self.cmbSupplier.currentData(),
            "cost_price": self.spnCostPrice.value(),
            "selling_price": self.spnSellingPrice.value(),
            "stock_qty": self.spnStockQty.value(),
            "image": self.txtImagePath.text().strip(),
        }


class ProductsPage(QWidget):
    def __init__(self, user: User, parent: Any = None) -> None:
        super().__init__(parent)
        uic.loadUi(str(UI_DIR / "products.ui"), self)
        self.user = user
        self.product_service = ProductService()
        self.category_service = CategoryService()
        self.supplier_service = SupplierService()
        self._products: list[Product] = []

        self._style_widgets()
        self._apply_permissions()

        self.tblProducts.setColumnCount(9)
        self.tblProducts.setHorizontalHeaderLabels(
            ["Photo", "ID", "Barcode", "Product Name", "Category", "Supplier", "Cost Price", "Selling Price", "Stock"]
        )
        hdr = self.tblProducts.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.tblProducts.setColumnWidth(0, 62)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(7, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(8, QHeaderView.ResizeMode.Fixed)
        self.tblProducts.setColumnWidth(8, 84)
        self.tblProducts.verticalHeader().setVisible(False)

        self.txtSearch.textChanged.connect(self.load_products)
        self.cmbCategoryFilter.currentIndexChanged.connect(self.load_products)
        self.btnRefresh.clicked.connect(self.refresh_data)
        self.btnAddProduct.clicked.connect(self._add_product)
        self.btnEditProduct.clicked.connect(self._edit_product)
        self.btnDeleteProduct.clicked.connect(self._delete_product)
        if self.user.is_admin:
            self.tblProducts.cellDoubleClicked.connect(lambda _r, _c: self._edit_product())

    def _style_widgets(self) -> None:
        self.lblPageTitle.setProperty("role", "pageHeading")
        self.lblPageSub.setProperty("role", "pageSubtitle")
        self.filterCard.setProperty("card", True)
        self.tableCard.setProperty("card", True)
        self.lblCountBadge.setProperty("role", "pillPrimary")
        self.btnAddProduct.setProperty("variant", "primary")
        self.btnEditProduct.setProperty("variant", "secondary")
        self.btnDeleteProduct.setProperty("variant", "danger")

    def _apply_permissions(self) -> None:
        is_admin = self.user.is_admin
        self.btnAddProduct.setVisible(is_admin)
        self.btnEditProduct.setVisible(is_admin)
        self.btnDeleteProduct.setVisible(is_admin)
        if not is_admin:
            self.lblPageSub.setText("Read-only catalog view (search products, prices, barcodes, and stock).")

    def set_search_query(self, query: str) -> None:
        self.txtSearch.setText(query)

    def refresh_data(self) -> None:
        current_cat = self.cmbCategoryFilter.currentData()
        self.cmbCategoryFilter.blockSignals(True)
        self.cmbCategoryFilter.clear()
        self.cmbCategoryFilter.addItem("All Categories", 0)
        try:
            for c in self.category_service.list_categories():
                self.cmbCategoryFilter.addItem(c.category_name, c.category_id)
        except Exception as exc:
            QMessageBox.critical(self, "Load Error", str(exc))
        idx = self.cmbCategoryFilter.findData(current_cat)
        self.cmbCategoryFilter.setCurrentIndex(idx if idx >= 0 else 0)
        self.cmbCategoryFilter.blockSignals(False)
        self.load_products()

    def load_products(self) -> None:
        store = branding_service.get_store_branding()
        currency = store.get("currency_symbol", "$")
        threshold = int(store.get("low_stock_threshold", 10))
        cat_id = self.cmbCategoryFilter.currentData()
        try:
            self._products = self.product_service.list_products(
                search=self.txtSearch.text(),
                category_id=cat_id if cat_id else None,
            )
        except Exception as exc:
            QMessageBox.critical(self, "Load Error", str(exc))
            return

        self.lblCountBadge.setText(f"{len(self._products)} products")
        self.tblProducts.clearContents()
        self.tblProducts.setRowCount(0)
        self.tblProducts.setRowCount(len(self._products))
        for r, p in enumerate(self._products):
            thumb_wrap = QWidget()
            thumb_wrap.setObjectName("prodThumbWrap")
            thumb_wrap.setStyleSheet("QWidget#prodThumbWrap { background: transparent; }")
            twl = QHBoxLayout(thumb_wrap)
            twl.setContentsMargins(0, 0, 0, 0)
            twl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            thumb = QLabel(thumb_wrap)
            thumb.setFixedSize(42, 42)
            thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
            thumb.setStyleSheet(
                "background-color: #FFFFFF; border-radius: 8px; border: 1px solid rgba(148,163,184,0.32); padding: 0px;"
            )
            thumb.setPixmap(get_product_pixmap(p.image, 40, 40, radius=7, fallback_name=p.product_name))
            twl.addWidget(thumb)
            self.tblProducts.setCellWidget(r, 0, thumb_wrap)

            id_item = QTableWidgetItem(str(p.product_id))
            id_item.setData(Qt.ItemDataRole.UserRole, p.product_id)
            self.tblProducts.setItem(r, 1, id_item)
            self.tblProducts.setItem(r, 2, QTableWidgetItem(p.barcode))
            self.tblProducts.setItem(r, 3, QTableWidgetItem(p.product_name))
            self.tblProducts.setItem(r, 4, QTableWidgetItem(p.category_name))
            self.tblProducts.setItem(r, 5, QTableWidgetItem(p.supplier_name))

            c_item = QTableWidgetItem(f"{currency}{p.cost_price:.2f}")
            c_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tblProducts.setItem(r, 6, c_item)

            s_item = QTableWidgetItem(f"{currency}{p.selling_price:.2f}")
            s_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tblProducts.setItem(r, 7, s_item)

            pill = QLabel(str(p.stock_qty))
            pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
            if p.stock_qty == 0:
                pill.setProperty("role", "pillDanger")
            elif p.stock_qty <= threshold:
                pill.setProperty("role", "pillWarning")
            else:
                pill.setProperty("role", "pillSuccess")
            self.tblProducts.setCellWidget(r, 8, pill)
            self.tblProducts.setRowHeight(r, 54)

    def _selected_product(self) -> Product | None:
        row = self.tblProducts.currentRow()
        if row < 0 or row >= len(self._products):
            return None
        return self._products[row]

    def _add_product(self) -> None:
        cats = self.category_service.list_categories()
        sups = self.supplier_service.list_suppliers()
        if not cats or not sups:
            QMessageBox.warning(self, "Missing Setup", "Please create at least one category and supplier first.")
            return
        dlg = ProductDialog(cats, sups, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            vals = dlg.get_values()
            try:
                self.product_service.create_product(self.user, **vals)
                clear_product_image_cache()
                self.load_products()
            except (DuplicateBarcodeError, ValueError) as exc:
                QMessageBox.warning(self, "Cannot Save Product", str(exc))
            except Exception as exc:
                QMessageBox.critical(self, "Error", str(exc))

    def _edit_product(self) -> None:
        prod = self._selected_product()
        if not prod:
            QMessageBox.information(self, "Select Product", "Please select a product to edit.")
            return
        cats = self.category_service.list_categories()
        sups = self.supplier_service.list_suppliers()
        dlg = ProductDialog(cats, sups, product=prod, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            vals = dlg.get_values()
            try:
                self.product_service.update_product(self.user, prod.product_id, **vals)
                clear_product_image_cache()
                self.load_products()
            except (DuplicateBarcodeError, ValueError) as exc:
                QMessageBox.warning(self, "Cannot Update Product", str(exc))
            except Exception as exc:
                QMessageBox.critical(self, "Error", str(exc))

    def _delete_product(self) -> None:
        prod = self._selected_product()
        if not prod:
            QMessageBox.information(self, "Select Product", "Please select a product to delete.")
            return
        ans = QMessageBox.question(
            self,
            "Confirm Delete",
            f"Delete product '{prod.product_name}' ({prod.barcode})?",
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        try:
            self.product_service.delete_product(self.user, prod.product_id)
            self.load_products()
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Delete Product", str(exc))
