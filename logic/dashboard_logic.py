"""Dashboard page controller with live KPIs, Matplotlib charts, and recent sales."""

from __future__ import annotations

from typing import Any, Callable

from PyQt6 import uic
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHeaderView, QLabel, QMessageBox, QTableWidgetItem, QWidget

from config.settings import UI_DIR
from logic.widgets.charts import CategoryDonutChart, SalesAreaChart
from logic.widgets.receipt_dialog import ReceiptDialog
from models.user import User
from services.branding_service import branding_service
from services.dashboard_service import DashboardService
from services.sale_service import SaleService


class DashboardPage(QWidget):
    def __init__(
        self,
        user: User,
        on_navigate: Callable[[str], None] | None = None,
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        uic.loadUi(str(UI_DIR / "dashboard.ui"), self)
        self.user = user
        self.on_navigate = on_navigate
        self.dashboard_service = DashboardService()
        self.sale_service = SaleService()

        self._style_widgets()

        self.sales_chart = SalesAreaChart(self.salesChartContainer)
        self.salesChartSlot.addWidget(self.sales_chart)

        self.category_chart = CategoryDonutChart(self.categoryChartContainer)
        self.categoryChartSlot.addWidget(self.category_chart)

        self.tblRecentSales.setColumnCount(5)
        self.tblRecentSales.setHorizontalHeaderLabels(
            ["Invoice No", "Customer", "Date / Time", "Total Amount", "Status"]
        )
        header = self.tblRecentSales.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.tblRecentSales.setColumnWidth(4, 92)
        self.tblRecentSales.verticalHeader().setVisible(False)
        self.tblRecentSales.cellDoubleClicked.connect(self._open_sale_receipt)

        self.cmbChartPeriod.currentIndexChanged.connect(self.refresh_data)
        self.btnRefreshDashboard.clicked.connect(self.refresh_data)
        self.btnOpenPosQuick.clicked.connect(lambda: self._nav("sales"))
        self.btnViewAllSales.clicked.connect(lambda: self._nav("reports" if self.user.is_admin else "sales"))

    def _style_widgets(self) -> None:
        self.lblWelcomeTitle.setProperty("role", "pageHeading")
        self.lblWelcomeSubtitle.setProperty("role", "pageSubtitle")
        self.btnOpenPosQuick.setProperty("variant", "primary")
        self.btnViewAllSales.setProperty("variant", "outlinePrimary")

        for card in (
            self.kpiTodayCard,
            self.kpiRevenueCard,
            self.kpiProductsCard,
            self.kpiLowStockCard,
            self.kpiCustomersCard,
        ):
            card.setProperty("kpiCard", True)

        for card in (self.salesChartCard, self.categoryChartCard, self.recentTxCard):
            card.setProperty("card", True)

        for lbl in (
            self.lblKpiTodayTitle,
            self.lblKpiRevenueTitle,
            self.lblKpiProductsTitle,
            self.lblKpiLowStockTitle,
            self.lblKpiCustomersTitle,
        ):
            lbl.setProperty("role", "kpiLabel")

        for lbl in (
            self.lblKpiTodaySub,
            self.lblKpiRevenueSub,
            self.lblKpiProductsSub,
            self.lblKpiLowStockSub,
            self.lblKpiCustomersSub,
        ):
            lbl.setProperty("role", "pageSubtitle")

        self.lblKpiTodayValue.setProperty("role", "kpiAccent")
        self.lblKpiRevenueValue.setProperty("role", "kpiValue")
        self.lblKpiProductsValue.setProperty("role", "kpiValue")
        self.lblKpiLowStockValue.setProperty("role", "kpiWarning")
        self.lblKpiCustomersValue.setProperty("role", "kpiValue")

        self.lblSalesChartTitle.setProperty("role", "sectionTitle")
        self.lblCategoryChartTitle.setProperty("role", "sectionTitle")
        self.lblRecentTitle.setProperty("role", "sectionTitle")
        self.lblChartTotalPill.setProperty("role", "pillPrimary")

    def _nav(self, page_key: str) -> None:
        if self.on_navigate:
            self.on_navigate(page_key)

    def refresh_data(self) -> None:
        store = branding_service.get_store_branding()
        app_name = branding_service.get_effective_app_name(self.user.user_id)
        currency = store.get("currency_symbol", "$")
        threshold = int(store.get("low_stock_threshold", 10))
        tokens = branding_service.get_effective_tokens(self.user.user_id)

        self.lblWelcomeTitle.setText(f"Welcome to {app_name}, {self.user.full_name}")
        self.lblWelcomeSubtitle.setText(
            store.get("tagline", "Live overview of sales, products, customers, and inventory alerts.")
        )

        try:
            metrics = self.dashboard_service.get_summary_metrics(low_stock_threshold=threshold)
            days = 7 if self.cmbChartPeriod.currentIndex() == 0 else 30
            self.lblSalesChartTitle.setText("Weekly Sales" if days == 7 else "Monthly Sales (30 Days)")
            labels, values, period_total = self.dashboard_service.get_sales_trend(days=days)
            cat_stats = self.dashboard_service.get_stock_by_category()
            recent = self.dashboard_service.get_recent_transactions(limit=6)
        except Exception as exc:
            QMessageBox.critical(self, "Dashboard Load Error", str(exc))
            return

        self.lblKpiTodayValue.setText(f"{currency}{metrics['today_sales']:,.2f}")
        self.lblKpiTodaySub.setText(f"{metrics['today_orders']} invoice(s) today")
        self.lblKpiRevenueValue.setText(f"{currency}{metrics['total_revenue']:,.2f}")
        self.lblKpiProductsValue.setText(f"{metrics['total_products']:,}")
        self.lblKpiLowStockValue.setText(f"{metrics['low_stock']:,}")
        self.lblKpiLowStockSub.setText(f"Items at or below {threshold} units")
        self.lblKpiCustomersValue.setText(f"{metrics['total_customers']:,}")

        self.lblChartTotalPill.setText(f"Total: {currency}{period_total:,.2f}")
        self.sales_chart.update_chart(labels, values, tokens, currency=currency)
        self.category_chart.update_chart(cat_stats, tokens)

        self.tblRecentSales.clearContents()
        self.tblRecentSales.setRowCount(0)
        self.tblRecentSales.setRowCount(len(recent))
        for row_idx, tx in enumerate(recent):
            dt_str = (
                tx["sale_date"].strftime("%Y-%m-%d %H:%M")
                if hasattr(tx["sale_date"], "strftime")
                else str(tx["sale_date"])
            )
            inv_item = QTableWidgetItem(tx["invoice_no"])
            inv_item.setData(Qt.ItemDataRole.UserRole, int(tx["sale_id"]))
            self.tblRecentSales.setItem(row_idx, 0, inv_item)
            self.tblRecentSales.setItem(row_idx, 1, QTableWidgetItem(tx["customer_name"]))
            self.tblRecentSales.setItem(row_idx, 2, QTableWidgetItem(dt_str))

            amt_item = QTableWidgetItem(f"{currency}{float(tx['total']):,.2f}")
            amt_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tblRecentSales.setItem(row_idx, 3, amt_item)

            pill = QLabel("Paid")
            pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
            pill.setProperty("role", "pillSuccess")
            self.tblRecentSales.setCellWidget(row_idx, 4, pill)
            self.tblRecentSales.setRowHeight(row_idx, 36)

    def _open_sale_receipt(self, row: int, _col: int) -> None:
        item = self.tblRecentSales.item(row, 0)
        if not item:
            return
        sale_id = item.data(Qt.ItemDataRole.UserRole)
        sale = self.sale_service.get_sale_by_id(int(sale_id))
        if sale:
            dlg = ReceiptDialog(sale, user_id=self.user.user_id, parent=self)
            dlg.exec()
