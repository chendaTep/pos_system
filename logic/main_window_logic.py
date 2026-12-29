"""Main application shell controller (sidebar navigation, RBAC, live theming, global search)."""

from __future__ import annotations

from datetime import date
from typing import Any

from PyQt6 import uic
from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QAction, QIcon, QPixmap
from PyQt6.QtWidgets import QApplication, QMainWindow, QMenu, QMessageBox, QPushButton

from config.settings import BASE_DIR, RESOURCES_DIR, UI_DIR
from logic.category_logic import CategoriesPage
from logic.customer_logic import CustomersPage
from logic.dashboard_logic import DashboardPage
from logic.inventory_logic import InventoryPage
from logic.product_logic import ProductsPage
from logic.report_logic import ReportsPage
from logic.sales_logic import SalesPage
from logic.settings_logic import SettingsPage
from logic.supplier_logic import SuppliersPage
from logic.user_logic import UsersPage
from logic.widgets.smooth_combo import enhance_all_combos
from logic.widgets.theme_customizer_dialog import ThemeCustomizerDialog
from models.user import User
from services.branding_service import branding_service


class MainWindow(QMainWindow):
    logout_requested = pyqtSignal()

    def __init__(self, user: User, parent: Any = None) -> None:
        super().__init__(parent)
        uic.loadUi(str(UI_DIR / "main_window.ui"), self)
        self.user = user

        self._nav_buttons: dict[str, QPushButton] = {
            "dashboard": self.btnNavDashboard,
            "sales": self.btnNavSales,
            "products": self.btnNavProducts,
            "categories": self.btnNavCategories,
            "suppliers": self.btnNavSuppliers,
            "customers": self.btnNavCustomers,
            "inventory": self.btnNavInventory,
            "reports": self.btnNavReports,
            "users": self.btnNavUsers,
            "settings": self.btnNavSettings,
        }
        self._page_titles: dict[str, str] = {
            "dashboard": "Dashboard",
            "sales": "Sales / POS Terminal",
            "products": "Products",
            "categories": "Categories",
            "suppliers": "Suppliers",
            "customers": "Customers",
            "inventory": "Stock & Inventory",
            "reports": "Reports & Exports",
            "users": "User Management",
            "settings": "Brand Studio & Settings",
        }
        self._admin_only_keys = {"categories", "suppliers", "reports", "users", "settings"}
        self._pages: dict[str, Any] = {}
        self._current_key = "dashboard"

        self._setup_icons()
        self._setup_pages()
        enhance_all_combos(self)
        self._apply_role_navigation()
        self._setup_user_menu()
        self._connect_signals()

        self.headerDateLabel.setText(date.today().strftime("%b %d, %Y"))

        branding_service.subscribe(self.apply_live_branding)
        self.apply_live_branding()
        self.navigate_to("dashboard")

    def closeEvent(self, event: Any) -> None:
        branding_service.unsubscribe(self.apply_live_branding)
        super().closeEvent(event)

    def _setup_icons(self) -> None:
        icon_map = {
            "dashboard": "dashboard.svg",
            "sales": "sales.svg",
            "products": "products.svg",
            "categories": "categories.svg",
            "suppliers": "suppliers.svg",
            "customers": "customers.svg",
            "inventory": "stock.svg",
            "reports": "reports.svg",
            "users": "users.svg",
            "settings": "settings.svg",
        }
        icons_dir = RESOURCES_DIR / "icons"
        for key, btn in self._nav_buttons.items():
            btn.setProperty("navItem", True)
            svg = icons_dir / icon_map[key]
            if svg.exists():
                btn.setIcon(QIcon(str(svg)))
                btn.setIconSize(QSize(18, 18))

        logout_svg = icons_dir / "logout.svg"
        if logout_svg.exists():
            self.btnLogout.setIcon(QIcon(str(logout_svg)))
            self.btnLogout.setIconSize(QSize(18, 18))

        pal_svg = icons_dir / "palette.svg"
        if pal_svg.exists():
            self.btnQuickTheme.setIcon(QIcon(str(pal_svg)))
            self.btnQuickTheme.setIconSize(QSize(16, 16))

    def _setup_pages(self) -> None:
        self._pages = {
            "dashboard": DashboardPage(self.user, on_navigate=self.navigate_to, parent=self),
            "sales": SalesPage(self.user, parent=self),
            "products": ProductsPage(self.user, parent=self),
            "categories": CategoriesPage(self.user, parent=self),
            "suppliers": SuppliersPage(self.user, parent=self),
            "customers": CustomersPage(self.user, parent=self),
            "inventory": InventoryPage(self.user, parent=self),
            "reports": ReportsPage(self.user, parent=self),
            "users": UsersPage(self.user, parent=self),
            "settings": SettingsPage(self.user, parent=self),
        }
        for page in self._pages.values():
            self.pageStack.addWidget(page)

    def _apply_role_navigation(self) -> None:
        for key, btn in self._nav_buttons.items():
            if key in self._admin_only_keys and not self.user.is_admin:
                btn.setVisible(False)
            else:
                btn.setVisible(True)

    def _setup_user_menu(self) -> None:
        menu = QMenu(self)
        menu.setObjectName("userDropdownMenu")
        act_customize = QAction("Personalize My Theme && Name...", self)
        act_customize.triggered.connect(self._open_theme_customizer)
        menu.addAction(act_customize)

        if self.user.is_admin:
            act_brand = QAction("Open Brand Studio && Settings", self)
            act_brand.triggered.connect(lambda: self.navigate_to("settings"))
            menu.addAction(act_brand)

        menu.addSeparator()
        act_logout = QAction("Log Out", self)
        act_logout.triggered.connect(self._handle_logout)
        menu.addAction(act_logout)
        self.userMenuButton.setMenu(menu)

    def _connect_signals(self) -> None:
        for key, btn in self._nav_buttons.items():
            btn.clicked.connect(lambda _c, k=key: self.navigate_to(k))
        self.btnLogout.clicked.connect(self._handle_logout)
        self.btnQuickTheme.clicked.connect(self._open_theme_customizer)
        self.globalSearchInput.returnPressed.connect(self._handle_global_search)

    def apply_live_branding(self) -> None:
        """Re-render QSS, update brand title/logo, user badge, and refresh active charts live."""
        app = QApplication.instance()
        if app is not None:
            qss = branding_service.build_stylesheet(self.user.user_id)
            app.setStyleSheet(qss)

        store = branding_service.get_store_branding()
        app_name = branding_service.get_effective_app_name(self.user.user_id)
        self.setWindowTitle(f"{app_name} — {self.user.full_name} ({self.user.role})")
        self.brandNameLabel.setText(app_name)
        self.brandTagLabel.setText(f"{self.user.role} Workspace")
        self.userMenuButton.setText(f"{self.user.full_name} ({self.user.role})")

        logo_rel = store.get("logo_path", "")
        if logo_rel and (BASE_DIR / logo_rel).exists():
            pix = QPixmap(str(BASE_DIR / logo_rel)).scaled(
                32, 32, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            self.brandMonogram.setPixmap(pix)
        else:
            self.brandMonogram.setPixmap(QPixmap())
            initials = "".join(w[0].upper() for w in app_name.split()[:2]) or "NM"
            self.brandMonogram.setText(initials)

        # Re-paint current page (so Matplotlib charts immediately adopt new colors)
        page = self._pages.get(self._current_key)
        if page is not None and hasattr(page, "refresh_data"):
            page.refresh_data()

    def navigate_to(self, page_key: str) -> None:
        if page_key in self._admin_only_keys and not self.user.is_admin:
            QMessageBox.warning(self, "Access Restricted", "This section is restricted to Administrators.")
            return
        if page_key not in self._pages:
            return

        self._current_key = page_key
        for k, btn in self._nav_buttons.items():
            btn.setChecked(k == page_key)

        self.headerTitleLabel.setText(self._page_titles.get(page_key, page_key.title()))
        widget = self._pages[page_key]
        self.pageStack.setCurrentWidget(widget)
        if hasattr(widget, "refresh_data"):
            widget.refresh_data()

    def _open_theme_customizer(self) -> None:
        dlg = ThemeCustomizerDialog(self.user, parent=self)
        dlg.exec()

    def _handle_global_search(self) -> None:
        query = self.globalSearchInput.text().strip()
        if not query:
            return
        self.navigate_to("products")
        self._pages["products"].set_search_query(query)

    def _handle_logout(self) -> None:
        ans = QMessageBox.question(self, "Log Out", "Sign out and return to the login screen?")
        if ans == QMessageBox.StandardButton.Yes:
            branding_service.unsubscribe(self.apply_live_branding)
            self.logout_requested.emit()
            self.close()
