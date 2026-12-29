"""Live MySQL KPI and chart data service for the Dashboard."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from config.database import DatabaseManager, db as default_db


class DashboardService:
    def __init__(self, db_manager: DatabaseManager = default_db) -> None:
        self.db = db_manager

    def get_summary_metrics(self, low_stock_threshold: int = 10) -> dict[str, Any]:
        today_row = self.db.fetch_one(
            """
            SELECT COALESCE(SUM(total), 0.00) AS today_sales,
                   COUNT(*) AS today_orders
            FROM sales
            WHERE DATE(sale_date) = CURDATE()
            """
        ) or {}
        rev_row = self.db.fetch_one(
            "SELECT COALESCE(SUM(total), 0.00) AS total_revenue FROM sales"
        ) or {}
        prod_row = self.db.fetch_one(
            "SELECT COUNT(*) AS total_products FROM products"
        ) or {}
        low_row = self.db.fetch_one(
            "SELECT COUNT(*) AS low_stock FROM products WHERE stock_qty <= %s",
            (int(low_stock_threshold),),
        ) or {}
        cust_row = self.db.fetch_one(
            "SELECT COUNT(*) AS total_customers FROM customers"
        ) or {}

        return {
            "today_sales": Decimal(str(today_row.get("today_sales", 0))),
            "today_orders": int(today_row.get("today_orders", 0)),
            "total_revenue": Decimal(str(rev_row.get("total_revenue", 0))),
            "total_products": int(prod_row.get("total_products", 0)),
            "low_stock": int(low_row.get("low_stock", 0)),
            "total_customers": int(cust_row.get("total_customers", 0)),
        }

    def get_sales_trend(self, days: int = 7) -> tuple[list[str], list[float], Decimal]:
        """Return (labels, values, period_total) over the last N days (zero-filled)."""
        today = date.today()
        start = today - timedelta(days=days - 1)
        rows = self.db.fetch_all(
            """
            SELECT DATE(sale_date) AS sale_day, COALESCE(SUM(total), 0.00) AS day_total
            FROM sales
            WHERE DATE(sale_date) >= %s
            GROUP BY DATE(sale_date)
            ORDER BY sale_day ASC
            """,
            (start,),
        )
        by_day = {r["sale_day"]: Decimal(str(r["day_total"])) for r in rows}

        labels: list[str] = []
        values: list[float] = []
        total = Decimal("0.00")
        for offset in range(days):
            d = start + timedelta(days=offset)
            val = by_day.get(d, Decimal("0.00"))
            labels.append(d.strftime("%a") if days <= 7 else d.strftime("%b %d"))
            values.append(float(val))
            total += val
        return labels, values, total

    def get_stock_by_category(self) -> list[dict[str, Any]]:
        rows = self.db.fetch_all(
            """
            SELECT c.category_name,
                   COUNT(p.product_id) AS product_count,
                   COALESCE(SUM(p.stock_qty), 0) AS total_units
            FROM categories c
            LEFT JOIN products p ON p.category_id = c.category_id
            GROUP BY c.category_id, c.category_name
            ORDER BY product_count DESC, c.category_name ASC
            """
        )
        total_products = sum(int(r["product_count"]) for r in rows) or 1
        result = []
        for r in rows:
            cnt = int(r["product_count"])
            result.append(
                {
                    "category_name": r["category_name"],
                    "product_count": cnt,
                    "total_units": int(r["total_units"]),
                    "percentage": round((cnt / total_products) * 100.0, 1),
                }
            )
        return result

    def get_recent_transactions(self, limit: int = 6) -> list[dict[str, Any]]:
        return self.db.fetch_all(
            """
            SELECT s.sale_id, s.invoice_no, c.customer_name, s.sale_date,
                   s.total, s.paid_amount
            FROM sales s
            JOIN customers c ON c.customer_id = s.customer_id
            ORDER BY s.sale_date DESC, s.sale_id DESC
            LIMIT %s
            """,
            (int(limit),),
        )
