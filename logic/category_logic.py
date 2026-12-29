"""Category management page controller."""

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
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from config.settings import UI_DIR
from models.category import Category
from models.user import User
from services.category_service import CategoryService


class CategoryDialog(QDialog):
    def __init__(self, category: Category | None = None, parent: Any = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit Category" if category else "Add Category")
        self.resize(420, 230)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        form = QFormLayout()
        self.txt_name = QLineEdit(category.category_name if category else "", self)
        self.txt_desc = QTextEdit(category.description if category else "", self)
        self.txt_desc.setMaximumHeight(90)
        form.addRow("Category Name *:", self.txt_name)
        form.addRow("Description:", self.txt_desc)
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
            QMessageBox.warning(self, "Validation", "Category name is required.")
            return
        self.accept()


class CategoriesPage(QWidget):
    def __init__(self, user: User, parent: Any = None) -> None:
        super().__init__(parent)
        uic.loadUi(str(UI_DIR / "categories.ui"), self)
        self.user = user
        self.service = CategoryService()
        self._items: list[Category] = []

        self.lblPageTitle.setProperty("role", "pageHeading")
        self.lblPageSub.setProperty("role", "pageSubtitle")
        self.filterCard.setProperty("card", True)
        self.tableCard.setProperty("card", True)
        self.btnAdd.setProperty("variant", "primary")
        self.btnEdit.setProperty("variant", "secondary")
        self.btnDelete.setProperty("variant", "danger")

        self.tblCategories.setColumnCount(4)
        self.tblCategories.setHorizontalHeaderLabels(["ID", "Category Name", "Description", "Products"])
        hdr = self.tblCategories.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.tblCategories.verticalHeader().setVisible(False)

        self.txtSearch.textChanged.connect(self.refresh_data)
        self.btnRefresh.clicked.connect(self.refresh_data)
        self.btnAdd.clicked.connect(self._add)
        self.btnEdit.clicked.connect(self._edit)
        self.btnDelete.clicked.connect(self._delete)
        self.tblCategories.cellDoubleClicked.connect(lambda _r, _c: self._edit())

    def refresh_data(self) -> None:
        try:
            self._items = self.service.list_categories(self.txtSearch.text())
        except Exception as exc:
            QMessageBox.critical(self, "Load Error", str(exc))
            return

        self.tblCategories.setRowCount(len(self._items))
        for r, c in enumerate(self._items):
            self.tblCategories.setItem(r, 0, QTableWidgetItem(str(c.category_id)))
            self.tblCategories.setItem(r, 1, QTableWidgetItem(c.category_name))
            self.tblCategories.setItem(r, 2, QTableWidgetItem(c.description))
            self.tblCategories.setItem(r, 3, QTableWidgetItem(str(c.product_count)))
            self.tblCategories.setRowHeight(r, 34)

    def _selected(self) -> Category | None:
        row = self.tblCategories.currentRow()
        return self._items[row] if 0 <= row < len(self._items) else None

    def _add(self) -> None:
        dlg = CategoryDialog(parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            try:
                self.service.create_category(self.user, dlg.txt_name.text(), dlg.txt_desc.toPlainText())
                self.refresh_data()
            except Exception as exc:
                QMessageBox.warning(self, "Error", str(exc))

    def _edit(self) -> None:
        item = self._selected()
        if not item:
            QMessageBox.information(self, "Select Category", "Please select a category to edit.")
            return
        dlg = CategoryDialog(item, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            try:
                self.service.update_category(
                    self.user, item.category_id, dlg.txt_name.text(), dlg.txt_desc.toPlainText()
                )
                self.refresh_data()
            except Exception as exc:
                QMessageBox.warning(self, "Error", str(exc))

    def _delete(self) -> None:
        item = self._selected()
        if not item:
            QMessageBox.information(self, "Select Category", "Please select a category to delete.")
            return
        if QMessageBox.question(self, "Confirm Delete", f"Delete category '{item.category_name}'?") != QMessageBox.StandardButton.Yes:
            return
        try:
            self.service.delete_category(self.user, item.category_id)
            self.refresh_data()
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Delete", str(exc))
