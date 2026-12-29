"""Inventory stock-in / stock-out, movement history, and low-stock alert service."""

from __future__ import annotations

from decimal import Decimal

from config.database import DatabaseManager, db as default_db
from models.product import Product
from models.stock import StockTransaction
from models.user import User
from services.auth_service import AuthService


class InsufficientStockError(ValueError):
    """Raised when a stock-out or sale exceeds available inventory."""


class StockService:
    def __init__(self, db_manager: DatabaseManager = default_db) -> None:
        self.db = db_manager

    def record_stock_in(
        self,
        acting_user: User,
        product_id: int,
        quantity: int,
        reference: str = "",
    ) -> int:
        AuthService.require_admin(acting_user)
        qty = int(quantity)
        if qty <= 0:
            raise ValueError("Stock-in quantity must be a positive integer.")

        with self.db.transaction() as (_, cursor):
            cursor.execute(
                "SELECT product_id, stock_qty FROM products WHERE product_id = %s FOR UPDATE",
                (product_id,),
            )
            row = cursor.fetchone()
            if not row:
                raise ValueError("Selected product does not exist.")

            new_qty = int(row["stock_qty"]) + qty
            cursor.execute(
                "UPDATE products SET stock_qty = %s WHERE product_id = %s",
                (new_qty, product_id),
            )
            cursor.execute(
                """
                INSERT INTO stock_transactions (product_id, user_id, transaction_type, quantity, reference)
                VALUES (%s, %s, 'IN', %s, %s)
                """,
                (product_id, acting_user.user_id, qty, reference.strip() or "SUPPLIER-RESTOCK"),
            )
            return new_qty

    def record_stock_out(
        self,
        acting_user: User,
        product_id: int,
        quantity: int,
        reference: str = "",
    ) -> int:
        AuthService.require_admin(acting_user)
        qty = int(quantity)
        if qty <= 0:
            raise ValueError("Stock-out quantity must be a positive integer.")

        with self.db.transaction() as (_, cursor):
            cursor.execute(
                "SELECT product_id, product_name, stock_qty FROM products WHERE product_id = %s FOR UPDATE",
                (product_id,),
            )
            row = cursor.fetchone()
            if not row:
                raise ValueError("Selected product does not exist.")

            current_qty = int(row["stock_qty"])
            if qty > current_qty:
                raise InsufficientStockError(
                    f"Insufficient stock for '{row['product_name']}': "
                    f"available {current_qty}, requested {qty}."
                )

            new_qty = current_qty - qty
            cursor.execute(
                "UPDATE products SET stock_qty = %s WHERE product_id = %s",
                (new_qty, product_id),
            )
            cursor.execute(
                """
                INSERT INTO stock_transactions (product_id, user_id, transaction_type, quantity, reference)
                VALUES (%s, %s, 'OUT', %s, %s)
                """,
                (product_id, acting_user.user_id, qty, reference.strip() or "MANUAL-STOCK-OUT"),
            )
            return new_qty

    def list_low_stock(self, threshold: int = 10) -> list[Product]:
        rows = self.db.fetch_all(
            """
            SELECT p.product_id, p.barcode, p.product_name, p.category_id, p.supplier_id,
                   p.cost_price, p.selling_price, p.stock_qty, COALESCE(p.image, '') AS image,
                   c.category_name, s.supplier_name
            FROM products p
            JOIN categories c ON c.category_id = p.category_id
            JOIN suppliers s ON s.supplier_id = p.supplier_id
            WHERE p.stock_qty <= %s
            ORDER BY p.stock_qty ASC, p.product_name ASC
            """,
            (int(threshold),),
        )
        return [
            Product(
                product_id=int(r["product_id"]),
                barcode=r["barcode"],
                product_name=r["product_name"],
                category_id=int(r["category_id"]),
                supplier_id=int(r["supplier_id"]),
                cost_price=Decimal(str(r["cost_price"])),
                selling_price=Decimal(str(r["selling_price"])),
                stock_qty=int(r["stock_qty"]),
                image=r["image"],
                category_name=r["category_name"],
                supplier_name=r["supplier_name"],
            )
            for r in rows
        ]

    def list_transactions(
        self,
        search: str = "",
        tx_type: str = "ALL",
        limit: int = 200,
    ) -> list[StockTransaction]:
        clauses = ["(p.product_name LIKE %s OR p.barcode LIKE %s OR COALESCE(st.reference, '') LIKE %s)"]
        like = f"%{search.strip()}%"
        params: list = [like, like, like]
        if tx_type in ("IN", "OUT"):
            clauses.append("st.transaction_type = %s")
            params.append(tx_type)
        params.append(int(limit))

        where_sql = " AND ".join(clauses)
        rows = self.db.fetch_all(
            f"""
            SELECT st.stock_id, st.product_id, p.product_name, p.barcode,
                   st.user_id, u.username, st.transaction_type, st.quantity,
                   st.transaction_date, COALESCE(st.reference, '') AS reference
            FROM stock_transactions st
            JOIN products p ON p.product_id = st.product_id
            JOIN users u ON u.user_id = st.user_id
            WHERE {where_sql}
            ORDER BY st.transaction_date DESC, st.stock_id DESC
            LIMIT %s
            """,
            tuple(params),
        )
        return [
            StockTransaction(
                stock_id=int(r["stock_id"]),
                product_id=int(r["product_id"]),
                product_name=r["product_name"],
                barcode=r["barcode"],
                user_id=int(r["user_id"]),
                username=r["username"],
                transaction_type=r["transaction_type"],
                quantity=int(r["quantity"]),
                transaction_date=r["transaction_date"],
                reference=r["reference"],
            )
            for r in rows
        ]
