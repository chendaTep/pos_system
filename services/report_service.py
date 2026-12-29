"""Reporting queries (sales, profit, best sellers, inventory, low stock) & CSV/Excel/HTML exporters."""

from __future__ import annotations

import csv
import html
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from config.database import DatabaseManager, db as default_db


class ReportService:
    def __init__(self, db_manager: DatabaseManager = default_db) -> None:
        self.db = db_manager

    def sales_by_date_range(
        self,
        start_date: date,
        end_date: date,
    ) -> dict[str, Any]:
        rows = self.db.fetch_all(
            """
            SELECT s.invoice_no,
                   s.sale_date,
                   c.customer_name,
                   u.full_name AS cashier_name,
                   s.subtotal,
                   s.discount,
                   s.total,
                   COALESCE(cost_agg.cogs, 0.00) AS total_cost,
                   (s.total - COALESCE(cost_agg.cogs, 0.00)) AS profit
            FROM sales s
            JOIN customers c ON c.customer_id = s.customer_id
            JOIN users u ON u.user_id = s.user_id
            LEFT JOIN (
                SELECT sale_id, SUM(unit_cost * quantity) AS cogs
                FROM sale_details
                GROUP BY sale_id
            ) cost_agg ON cost_agg.sale_id = s.sale_id
            WHERE DATE(s.sale_date) BETWEEN %s AND %s
            ORDER BY s.sale_date DESC, s.sale_id DESC
            """,
            (start_date, end_date),
        )
        total_revenue = sum((Decimal(str(r["total"])) for r in rows), Decimal("0.00"))
        total_discount = sum((Decimal(str(r["discount"])) for r in rows), Decimal("0.00"))
        total_cost = sum((Decimal(str(r["total_cost"])) for r in rows), Decimal("0.00"))
        total_profit = sum((Decimal(str(r["profit"])) for r in rows), Decimal("0.00"))

        headers = ["Invoice No", "Date", "Customer", "Cashier", "Subtotal", "Discount", "Total", "Cost", "Profit"]
        table_rows = [
            [
                r["invoice_no"],
                r["sale_date"].strftime("%Y-%m-%d %H:%M") if hasattr(r["sale_date"], "strftime") else str(r["sale_date"]),
                r["customer_name"],
                r["cashier_name"],
                f"{Decimal(str(r['subtotal'])):.2f}",
                f"{Decimal(str(r['discount'])):.2f}",
                f"{Decimal(str(r['total'])):.2f}",
                f"{Decimal(str(r['total_cost'])):.2f}",
                f"{Decimal(str(r['profit'])):.2f}",
            ]
            for r in rows
        ]
        return {
            "title": f"Sales Report ({start_date} to {end_date})",
            "headers": headers,
            "rows": table_rows,
            "summary": {
                "Transactions": str(len(rows)),
                "Total Revenue": f"${total_revenue:,.2f}",
                "Total Cost (COGS)": f"${total_cost:,.2f}",
                "Total Discounts": f"${total_discount:,.2f}",
                "Net Profit": f"${total_profit:,.2f}",
            },
            "raw_totals": {
                "count": len(rows),
                "revenue": total_revenue,
                "cost": total_cost,
                "discount": total_discount,
                "profit": total_profit,
            },
        }

    def daily_sales_report(self, target_date: date | None = None) -> dict[str, Any]:
        d = target_date or date.today()
        report = self.sales_by_date_range(d, d)
        report["title"] = f"Daily Sales Report ({d.strftime('%Y-%m-%d')})"
        return report

    def monthly_sales_report(self, year: int, month: int) -> dict[str, Any]:
        start = date(year, month, 1)
        if month == 12:
            end = date(year, 12, 31)
        else:
            from datetime import timedelta
            end = date(year, month + 1, 1) - timedelta(days=1)
        report = self.sales_by_date_range(start, end)
        report["title"] = f"Monthly Sales Report ({start.strftime('%B %Y')})"
        return report

    def best_selling_products(self, start_date: date, end_date: date, limit: int = 25) -> dict[str, Any]:
        rows = self.db.fetch_all(
            """
            SELECT p.barcode, p.product_name, c.category_name,
                   SUM(sd.quantity) AS units_sold,
                   SUM(sd.line_total) AS gross_sales,
                   SUM(sd.unit_cost * sd.quantity) AS total_cost,
                   SUM(sd.line_total - (sd.unit_cost * sd.quantity)) AS gross_profit
            FROM sale_details sd
            JOIN sales s ON s.sale_id = sd.sale_id
            JOIN products p ON p.product_id = sd.product_id
            JOIN categories c ON c.category_id = p.category_id
            WHERE DATE(s.sale_date) BETWEEN %s AND %s
            GROUP BY p.product_id, p.barcode, p.product_name, c.category_name
            ORDER BY units_sold DESC, gross_sales DESC
            LIMIT %s
            """,
            (start_date, end_date, int(limit)),
        )
        total_units = sum(int(r["units_sold"]) for r in rows)
        total_sales = sum((Decimal(str(r["gross_sales"])) for r in rows), Decimal("0.00"))
        total_profit = sum((Decimal(str(r["gross_profit"])) for r in rows), Decimal("0.00"))

        headers = ["Barcode", "Product", "Category", "Units Sold", "Gross Sales", "Cost", "Gross Profit"]
        table_rows = [
            [
                r["barcode"],
                r["product_name"],
                r["category_name"],
                str(int(r["units_sold"])),
                f"{Decimal(str(r['gross_sales'])):.2f}",
                f"{Decimal(str(r['total_cost'])):.2f}",
                f"{Decimal(str(r['gross_profit'])):.2f}",
            ]
            for r in rows
        ]
        return {
            "title": f"Best-Selling Products ({start_date} to {end_date})",
            "headers": headers,
            "rows": table_rows,
            "summary": {
                "Products Sold": str(len(rows)),
                "Total Units": str(total_units),
                "Gross Sales": f"${total_sales:,.2f}",
                "Gross Profit": f"${total_profit:,.2f}",
            },
        }

    def current_inventory_report(self) -> dict[str, Any]:
        rows = self.db.fetch_all(
            """
            SELECT p.barcode, p.product_name, c.category_name, s.supplier_name,
                   p.cost_price, p.selling_price, p.stock_qty,
                   (p.cost_price * p.stock_qty) AS cost_value,
                   (p.selling_price * p.stock_qty) AS retail_value
            FROM products p
            JOIN categories c ON c.category_id = p.category_id
            JOIN suppliers s ON s.supplier_id = p.supplier_id
            ORDER BY c.category_name ASC, p.product_name ASC
            """
        )
        total_units = sum(int(r["stock_qty"]) for r in rows)
        cost_val = sum((Decimal(str(r["cost_value"])) for r in rows), Decimal("0.00"))
        retail_val = sum((Decimal(str(r["retail_value"])) for r in rows), Decimal("0.00"))

        headers = ["Barcode", "Product", "Category", "Supplier", "Cost", "Selling", "Stock Qty", "Cost Value", "Retail Value"]
        table_rows = [
            [
                r["barcode"],
                r["product_name"],
                r["category_name"],
                r["supplier_name"],
                f"{Decimal(str(r['cost_price'])):.2f}",
                f"{Decimal(str(r['selling_price'])):.2f}",
                str(int(r["stock_qty"])),
                f"{Decimal(str(r['cost_value'])):.2f}",
                f"{Decimal(str(r['retail_value'])):.2f}",
            ]
            for r in rows
        ]
        return {
            "title": "Current Inventory Valuation Report",
            "headers": headers,
            "rows": table_rows,
            "summary": {
                "Total SKUs": str(len(rows)),
                "Total Units": f"{total_units:,}",
                "Inventory Cost Value": f"${cost_val:,.2f}",
                "Inventory Retail Value": f"${retail_val:,.2f}",
            },
        }

    def low_stock_report(self, threshold: int = 10) -> dict[str, Any]:
        rows = self.db.fetch_all(
            """
            SELECT p.barcode, p.product_name, c.category_name, s.supplier_name,
                   s.phone AS supplier_phone, p.stock_qty, p.cost_price
            FROM products p
            JOIN categories c ON c.category_id = p.category_id
            JOIN suppliers s ON s.supplier_id = p.supplier_id
            WHERE p.stock_qty <= %s
            ORDER BY p.stock_qty ASC, p.product_name ASC
            """,
            (int(threshold),),
        )
        headers = ["Barcode", "Product", "Category", "Supplier", "Supplier Phone", "Stock Qty", "Unit Cost"]
        table_rows = [
            [
                r["barcode"],
                r["product_name"],
                r["category_name"],
                r["supplier_name"],
                r["supplier_phone"],
                str(int(r["stock_qty"])),
                f"{Decimal(str(r['cost_price'])):.2f}",
            ]
            for r in rows
        ]
        return {
            "title": f"Low-Stock Alert Report (Qty <= {threshold})",
            "headers": headers,
            "rows": table_rows,
            "summary": {
                "Low-Stock Items": str(len(rows)),
                "Threshold": f"<= {threshold} units",
            },
        }

    @staticmethod
    def export_csv(filepath: str | Path, headers: list[str], rows: list[list[str]]) -> Path:
        out = Path(filepath)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(headers)
            writer.writerows(rows)
        return out

    @staticmethod
    def export_excel(
        filepath: str | Path,
        title: str,
        headers: list[str],
        rows: list[list[str]],
        summary: dict[str, str] | None = None,
        accent_hex: str = "0D9488",
    ) -> Path:
        out = Path(filepath)
        out.parent.mkdir(parents=True, exist_ok=True)
        wb = Workbook()
        ws = wb.active
        ws.title = "Report"

        clean_accent = accent_hex.lstrip("#")
        if len(clean_accent) != 6:
            clean_accent = "0D9488"

        ws.append([title])
        ws["A1"].font = Font(size=14, bold=True, color=clean_accent)
        ws.append([f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"])
        ws["A2"].font = Font(size=10, italic=True, color="64748B")
        ws.append([])

        header_row_idx = ws.max_row + 1
        ws.append(headers)
        header_fill = PatternFill(start_color=clean_accent, end_color=clean_accent, fill_type="solid")
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=header_row_idx, column=col_idx)
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center")

        for r in rows:
            ws.append(r)

        if summary:
            ws.append([])
            ws.append(["Summary"])
            ws.cell(row=ws.max_row, column=1).font = Font(bold=True, size=11)
            for k, v in summary.items():
                ws.append([k, v])
                ws.cell(row=ws.max_row, column=1).font = Font(bold=True)

        for col in ws.columns:
            max_len = max((len(str(c.value or "")) for c in col), default=10)
            ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 4, 12), 42)

        wb.save(out)
        return out

    @staticmethod
    def build_report_html(
        title: str,
        headers: list[str],
        rows: list[list[str]],
        summary: dict[str, str],
        store_name: str = "NovaMart POS",
        accent_hex: str = "#0D9488",
    ) -> str:
        summary_cards = "".join(
            f"<td style='padding:6pt 10pt;border:1pt solid #E2E8F0;background-color:#F8FAFC;'>"
            f"<div style='font-size:8.5pt;color:#64748B;'>{html.escape(k)}</div>"
            f"<div style='font-size:12pt;font-weight:bold;color:#0F172A;'>{html.escape(v)}</div></td>"
            for k, v in summary.items()
        )
        head_cells = "".join(
            f"<th style='padding:6pt 6pt;background-color:{accent_hex};color:#FFFFFF;text-align:left;font-size:9pt;'>"
            f"{html.escape(h)}</th>"
            for h in headers
        )
        body_rows = ""
        for idx, r in enumerate(rows):
            bg = "#FFFFFF" if idx % 2 == 0 else "#F8FAFC"
            cells = "".join(
                f"<td style='padding:5pt 6pt;border-bottom:0.75pt solid #E2E8F0;font-size:8.5pt;'>"
                f"{html.escape(str(c))}</td>"
                for c in r
            )
            body_rows += f"<tr style='background-color:{bg};'>{cells}</tr>"
        if not rows:
            body_rows = f"<tr><td colspan='{len(headers)}' style='padding:14pt;text-align:center;font-size:9.5pt;color:#64748B;'>No records found.</td></tr>"

        return f"""
        <html>
        <body style="font-family: 'Segoe UI', Arial, sans-serif; color: #0F172A; margin: 10pt;">
            <div style="border-bottom: 2pt solid {accent_hex}; padding-bottom: 6pt; margin-bottom: 10pt;">
                <div style="font-size:17pt; font-weight:700; color:{accent_hex}; margin:0;">{html.escape(store_name)}</div>
                <div style="font-size:12pt; font-weight:700; margin:3pt 0 2pt 0;">{html.escape(title)}</div>
                <div style="font-size:8.5pt; color:#64748B;">Generated on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</div>
            </div>
            <table width="100%" cellspacing="6" cellpadding="0" style="margin-bottom: 10pt;">
                <tr>{summary_cards}</tr>
            </table>
            <table width="100%" cellspacing="0" cellpadding="4" style="border-collapse:collapse; border:0.75pt solid #E2E8F0;">
                <thead><tr>{head_cells}</tr></thead>
                <tbody>{body_rows}</tbody>
            </table>
        </body>
        </html>
        """
