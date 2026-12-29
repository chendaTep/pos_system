"""Reports & Export (CSV, Excel, PDF) page controller."""

from __future__ import annotations

from typing import Any

from PyQt6 import uic
from PyQt6.QtCore import QDate, QMarginsF, QSizeF
from PyQt6.QtGui import QPageLayout, QPageSize, QTextDocument
from PyQt6.QtPrintSupport import QPrinter
from PyQt6.QtWidgets import (
    QFileDialog,
    QHeaderView,
    QLabel,
    QMessageBox,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from config.settings import UI_DIR
from models.user import User
from services.branding_service import branding_service
from services.report_service import ReportService


class ReportsPage(QWidget):
    def __init__(self, user: User, parent: Any = None) -> None:
        super().__init__(parent)
        uic.loadUi(str(UI_DIR / "reports.ui"), self)
        self.user = user
        self.service = ReportService()
        self._current_report: dict[str, Any] | None = None

        self.lblPageTitle.setProperty("role", "pageHeading")
        self.lblPageSub.setProperty("role", "pageSubtitle")
        self.lblReportHeading.setProperty("role", "sectionTitle")
        self.filterCard.setProperty("card", True)
        self.summaryStripCard.setProperty("card", True)
        self.tableCard.setProperty("card", True)
        self.btnGenerate.setProperty("variant", "primary")
        self.btnExportCsv.setProperty("variant", "outlinePrimary")
        self.btnExportExcel.setProperty("variant", "secondary")
        self.btnExportPdf.setProperty("variant", "primary")

        today = QDate.currentDate()
        self.dtStart.setDisplayFormat("yyyy-MM-dd")
        self.dtEnd.setDisplayFormat("yyyy-MM-dd")
        self.dtStart.setMinimumWidth(128)
        self.dtEnd.setMinimumWidth(128)
        self.dtStart.setDate(today.addDays(-30))
        self.dtEnd.setDate(today)
        self.tblReport.verticalHeader().setVisible(False)

        self.cmbReportType.currentIndexChanged.connect(self._on_type_changed)
        self.btnGenerate.clicked.connect(self.generate_report)
        self.btnExportCsv.clicked.connect(self._export_csv)
        self.btnExportExcel.clicked.connect(self._export_excel)
        self.btnExportPdf.clicked.connect(self._export_pdf)

    def refresh_data(self) -> None:
        self._on_type_changed()
        self.generate_report()

    def _on_type_changed(self) -> None:
        idx = self.cmbReportType.currentIndex()
        # 0: Daily (uses End date), 1: Monthly (uses End date month), 2 & 3: Range, 4 & 5: Inventory
        show_start = idx in (2, 3)
        show_end = idx in (0, 1, 2, 3)
        self.lblFrom.setVisible(show_start)
        self.dtStart.setVisible(show_start)
        self.lblTo.setText("Date:" if idx in (0, 1) else "To:")
        self.lblTo.setVisible(show_end)
        self.dtEnd.setVisible(show_end)

    def generate_report(self) -> None:
        idx = self.cmbReportType.currentIndex()
        start_d = self.dtStart.date().toPyDate()
        end_d = self.dtEnd.date().toPyDate()
        if idx in (2, 3) and start_d > end_d:
            QMessageBox.warning(self, "Date Range", "'From' date cannot be after 'To' date.")
            return

        threshold = int(branding_service.get_store_branding().get("low_stock_threshold", 10))
        try:
            if idx == 0:
                report = self.service.daily_sales_report(end_d)
            elif idx == 1:
                report = self.service.monthly_sales_report(end_d.year, end_d.month)
            elif idx == 2:
                report = self.service.sales_by_date_range(start_d, end_d)
            elif idx == 3:
                report = self.service.best_selling_products(start_d, end_d)
            elif idx == 4:
                report = self.service.current_inventory_report()
            else:
                report = self.service.low_stock_report(threshold=threshold)
        except Exception as exc:
            QMessageBox.critical(self, "Report Error", str(exc))
            return

        self._current_report = report
        self.lblReportHeading.setText(report["title"])
        self._render_summary(report.get("summary", {}))
        self._render_table(report["headers"], report["rows"])

    def _render_summary(self, summary: dict[str, str]) -> None:
        while self.summaryStripLayout.count():
            child = self.summaryStripLayout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        for key, val in summary.items():
            box = QWidget()
            vl = QVBoxLayout(box)
            vl.setContentsMargins(6, 2, 6, 2)
            vl.setSpacing(2)
            lk = QLabel(key)
            lk.setProperty("role", "kpiLabel")
            lv = QLabel(str(val))
            lv.setProperty("role", "kpiAccent" if "Profit" in key or "Revenue" in key else "sectionTitle")
            vl.addWidget(lk)
            vl.addWidget(lv)
            self.summaryStripLayout.addWidget(box)
        self.summaryStripLayout.addStretch()

    def _render_table(self, headers: list[str], rows: list[list[str]]) -> None:
        self.tblReport.clear()
        self.tblReport.setColumnCount(len(headers))
        self.tblReport.setHorizontalHeaderLabels(headers)
        self.tblReport.setRowCount(len(rows))
        hdr = self.tblReport.horizontalHeader()
        for col in range(len(headers)):
            hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.Stretch if col in (1, 2) else QHeaderView.ResizeMode.ResizeToContents)
        for r, row_vals in enumerate(rows):
            for c, v in enumerate(row_vals):
                self.tblReport.setItem(r, c, QTableWidgetItem(str(v)))
            self.tblReport.setRowHeight(r, 32)

    def _export_csv(self) -> None:
        if not self._current_report:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export CSV Report", "report.csv", "CSV Files (*.csv)")
        if not path:
            return
        try:
            self.service.export_csv(path, self._current_report["headers"], self._current_report["rows"])
            QMessageBox.information(self, "Exported", f"CSV report saved to:\n{path}")
        except Exception as exc:
            QMessageBox.critical(self, "Export Error", str(exc))

    def _export_excel(self) -> None:
        if not self._current_report:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export Excel Report", "report.xlsx", "Excel Files (*.xlsx)")
        if not path:
            return
        tokens = branding_service.get_effective_tokens(self.user.user_id)
        try:
            self.service.export_excel(
                path,
                self._current_report["title"],
                self._current_report["headers"],
                self._current_report["rows"],
                self._current_report.get("summary"),
                accent_hex=tokens.primary,
            )
            QMessageBox.information(self, "Exported", f"Excel report saved to:\n{path}")
        except Exception as exc:
            QMessageBox.critical(self, "Export Error", str(exc))

    def _export_pdf(self) -> None:
        if not self._current_report:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export PDF Report", "report.pdf", "PDF Files (*.pdf)")
        if not path:
            return
        tokens = branding_service.get_effective_tokens(self.user.user_id)
        store_name = branding_service.get_effective_app_name(self.user.user_id)
        html_doc = self.service.build_report_html(
            title=self._current_report["title"],
            headers=self._current_report["headers"],
            rows=self._current_report["rows"],
            summary=self._current_report.get("summary", {}),
            store_name=store_name,
            accent_hex=tokens.primary,
        )
        if not path.lower().endswith(".pdf"):
            path = f"{path}.pdf"
        try:
            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
            printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
            printer.setPageOrientation(
                QPageLayout.Orientation.Landscape
                if len(self._current_report["headers"]) >= 7
                else QPageLayout.Orientation.Portrait
            )
            printer.setPageMargins(QMarginsF(12, 12, 12, 12), QPageLayout.Unit.Millimeter)
            printer.setOutputFileName(path)
            doc = QTextDocument()
            # Attach printer as paint device BEFORE setHtml so CSS pt sizes scale to printer DPI
            doc.documentLayout().setPaintDevice(printer)
            doc.setHtml(html_doc)
            page_rect = printer.pageRect(QPrinter.Unit.DevicePixel)
            doc.setPageSize(QSizeF(page_rect.width(), page_rect.height()))
            doc.print(printer)
            QMessageBox.information(self, "Exported", f"PDF report saved to:\n{path}")
        except Exception as exc:
            QMessageBox.critical(self, "Export Error", str(exc))
