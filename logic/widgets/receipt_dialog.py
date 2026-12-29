"""Formatted invoice / receipt preview dialog with Print and Save PDF support."""

from __future__ import annotations

import html
from typing import Any

from PyQt6.QtCore import QMarginsF, QSizeF
from PyQt6.QtGui import QPageLayout, QPageSize, QTextDocument
from PyQt6.QtPrintSupport import QPrintDialog, QPrinter
from PyQt6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QMessageBox,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)

from models.sale import Sale
from services.branding_service import branding_service


def build_receipt_html(sale: Sale, user_id: int | None = None) -> str:
    store = branding_service.get_store_branding()
    tokens = branding_service.get_effective_tokens(user_id)
    app_name = branding_service.get_effective_app_name(user_id)
    currency = store.get("currency_symbol", "$")
    address = store.get("store_address", "")
    phone = store.get("store_phone", "")
    footer = store.get("receipt_footer", "Thank you for shopping with us!")

    item_rows = ""
    for d in sale.details:
        item_rows += f"""
        <tr>
            <td style="padding:5pt 6pt;border-bottom:0.75pt solid #E2E8F0;font-size:9.5pt;">{html.escape(d.product_name)}</td>
            <td style="padding:5pt 6pt;border-bottom:0.75pt solid #E2E8F0;text-align:center;font-size:9.5pt;">{d.quantity}</td>
            <td style="padding:5pt 6pt;border-bottom:0.75pt solid #E2E8F0;text-align:right;font-size:9.5pt;">{currency}{d.unit_price:.2f}</td>
            <td style="padding:5pt 6pt;border-bottom:0.75pt solid #E2E8F0;text-align:right;font-weight:600;font-size:9.5pt;">{currency}{d.line_total:.2f}</td>
        </tr>
        """

    sale_dt = sale.sale_date.strftime("%Y-%m-%d %H:%M:%S") if hasattr(sale.sale_date, "strftime") else str(sale.sale_date)

    return f"""
    <html>
    <body style="font-family:'Segoe UI', Arial, sans-serif; color:#0F172A; margin:12pt; background:#FFFFFF;">
        <div style="text-align:center; border-bottom:2pt solid {tokens.primary}; padding-bottom:8pt; margin-bottom:10pt;">
            <div style="font-size:18pt; font-weight:700; color:{tokens.primary}; margin:0;">{html.escape(app_name)}</div>
            <div style="font-size:9pt; color:#475569; margin-top:2pt;">{html.escape(address)}</div>
            <div style="font-size:9pt; color:#475569;">Tel: {html.escape(phone)}</div>
        </div>

        <table width="100%" style="font-size:9.5pt; margin-bottom:10pt;">
            <tr>
                <td style="padding:2pt 0;"><b>Invoice:</b> {html.escape(sale.invoice_no)}</td>
                <td style="padding:2pt 0; text-align:right;"><b>Date:</b> {html.escape(sale_dt)}</td>
            </tr>
            <tr>
                <td style="padding:2pt 0;"><b>Customer:</b> {html.escape(sale.customer_name)}</td>
                <td style="padding:2pt 0; text-align:right;"><b>Cashier:</b> {html.escape(sale.cashier_name)}</td>
            </tr>
        </table>

        <table width="100%" cellspacing="0" cellpadding="6" style="border-collapse:collapse; font-size:9.5pt; margin-bottom:10pt;">
            <thead>
                <tr style="background-color:{tokens.primary}; color:#FFFFFF;">
                    <th style="padding:7pt 8pt; text-align:left; font-size:9.5pt;">Product</th>
                    <th style="padding:7pt 8pt; text-align:center; font-size:9.5pt;">Qty</th>
                    <th style="padding:7pt 8pt; text-align:right; font-size:9.5pt;">Unit Price</th>
                    <th style="padding:7pt 8pt; text-align:right; font-size:9.5pt;">Total</th>
                </tr>
            </thead>
            <tbody>
                {item_rows}
            </tbody>
        </table>

        <table width="100%" style="font-size:10pt; margin-top:6pt;">
            <tr>
                <td style="padding:3pt 0; color:#475569;">Subtotal</td>
                <td style="padding:3pt 0; text-align:right;">{currency}{sale.subtotal:.2f}</td>
            </tr>
            <tr>
                <td style="padding:3pt 0; color:#475569;">Discount</td>
                <td style="padding:3pt 0; text-align:right; color:#DC2626;">-{currency}{sale.discount:.2f}</td>
            </tr>
            <tr>
                <td style="padding:6pt 0; font-size:12.5pt; font-weight:700; border-top:1pt solid #CBD5E1;">Grand Total</td>
                <td style="padding:6pt 0; font-size:12.5pt; font-weight:700; text-align:right; color:{tokens.primary}; border-top:1pt solid #CBD5E1;">{currency}{sale.total:.2f}</td>
            </tr>
            <tr>
                <td style="padding:3pt 0; color:#475569;">Amount Paid</td>
                <td style="padding:3pt 0; text-align:right;">{currency}{sale.paid_amount:.2f}</td>
            </tr>
            <tr>
                <td style="padding:3pt 0; font-weight:600;">Change</td>
                <td style="padding:3pt 0; text-align:right; font-weight:600;">{currency}{sale.change_amount:.2f}</td>
            </tr>
        </table>

        <div style="text-align:center; margin-top:16pt; padding-top:8pt; border-top:1pt dashed #CBD5E1; font-size:9pt; color:#64748B;">
            {html.escape(footer)}
        </div>
    </body>
    </html>
    """


class ReceiptDialog(QDialog):
    """Displays a printable & PDF-exportable sales receipt."""

    def __init__(self, sale: Sale, user_id: int | None = None, parent: Any = None) -> None:
        super().__init__(parent)
        self.sale = sale
        self.receipt_html = build_receipt_html(sale, user_id=user_id)
        self.setWindowTitle(f"Receipt — {sale.invoice_no}")
        self.resize(460, 620)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        self.viewer = QTextBrowser(self)
        self.viewer.setHtml(self.receipt_html)
        self.viewer.setStyleSheet("background:#FFFFFF; border:1px solid #CBD5E1; border-radius:10px;")
        layout.addWidget(self.viewer)

        btn_row = QHBoxLayout()
        btn_pdf = QPushButton("Save as PDF", self)
        btn_pdf.setProperty("variant", "secondary")
        btn_pdf.clicked.connect(self._save_pdf)

        btn_print = QPushButton("Print Receipt", self)
        btn_print.setProperty("variant", "primary")
        btn_print.clicked.connect(self._print_receipt)

        btn_close = QPushButton("Close", self)
        btn_close.clicked.connect(self.accept)

        btn_row.addWidget(btn_pdf)
        btn_row.addWidget(btn_print)
        btn_row.addStretch()
        btn_row.addWidget(btn_close)
        layout.addLayout(btn_row)

    def _render_to_printer(self, printer: QPrinter) -> None:
        doc = QTextDocument()
        # Attach printer as paint device BEFORE setHtml so CSS pt sizes scale to printer DPI
        doc.documentLayout().setPaintDevice(printer)
        doc.setHtml(self.receipt_html)
        page_rect = printer.pageRect(QPrinter.Unit.DevicePixel)
        doc.setPageSize(QSizeF(page_rect.width(), page_rect.height()))
        doc.print(printer)

    def _print_receipt(self) -> None:
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        printer.setPageMargins(QMarginsF(14, 14, 14, 14), QPageLayout.Unit.Millimeter)
        dlg = QPrintDialog(printer, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._render_to_printer(printer)

    def _save_pdf(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Receipt as PDF",
            f"{self.sale.invoice_no}.pdf",
            "PDF Files (*.pdf)",
        )
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path = f"{path}.pdf"
        try:
            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
            printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
            printer.setPageMargins(QMarginsF(14, 14, 14, 14), QPageLayout.Unit.Millimeter)
            printer.setOutputFileName(path)
            self._render_to_printer(printer)
            QMessageBox.information(self, "PDF Saved", f"Receipt saved to:\n{path}")
        except Exception as exc:
            QMessageBox.critical(self, "PDF Export Error", f"Could not save PDF:\n{exc}")
