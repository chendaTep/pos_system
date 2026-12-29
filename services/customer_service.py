"""Customer management and purchase history service."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from mysql.connector import IntegrityError

from config.database import DatabaseManager, db as default_db
from models.customer import Customer
from models.user import User
from services.auth_service import AuthService


class CustomerService:
    def __init__(self, db_manager: DatabaseManager = default_db) -> None:
        self.db = db_manager

    def list_customers(self, search: str = "") -> list[Customer]:
        like = f"%{search.strip()}%"
        rows = self.db.fetch_all(
            """
            SELECT c.customer_id, c.customer_name,
                   COALESCE(c.phone, '') AS phone,
                   COALESCE(c.address, '') AS address,
                   COUNT(s.sale_id) AS total_orders,
                   COALESCE(SUM(s.total), 0.00) AS total_spent
            FROM customers c
            LEFT JOIN sales s ON s.customer_id = c.customer_id
            WHERE c.customer_name LIKE %s OR COALESCE(c.phone, '') LIKE %s OR COALESCE(c.address, '') LIKE %s
            GROUP BY c.customer_id, c.customer_name, c.phone, c.address
            ORDER BY (c.customer_name = 'Walk-in Customer') DESC, c.customer_name ASC
            """,
            (like, like, like),
        )
        return [
            Customer(
                customer_id=int(r["customer_id"]),
                customer_name=r["customer_name"],
                phone=r["phone"],
                address=r["address"],
                total_orders=int(r["total_orders"]),
                total_spent=Decimal(str(r["total_spent"])),
            )
            for r in rows
        ]

    def create_customer(self, name: str, phone: str = "", address: str = "") -> int:
        c_name = name.strip()
        if not c_name:
            raise ValueError("Customer name is required.")
        return self.db.execute(
            "INSERT INTO customers (customer_name, phone, address) VALUES (%s, %s, %s)",
            (c_name, phone.strip(), address.strip()),
        )

    def update_customer(self, customer_id: int, name: str, phone: str = "", address: str = "") -> None:
        c_name = name.strip()
        if not c_name:
            raise ValueError("Customer name is required.")
        self.db.execute(
            "UPDATE customers SET customer_name = %s, phone = %s, address = %s WHERE customer_id = %s",
            (c_name, phone.strip(), address.strip(), customer_id),
        )

    def delete_customer(self, acting_user: User, customer_id: int) -> None:
        AuthService.require_admin(acting_user)
        row = self.db.fetch_one("SELECT customer_name FROM customers WHERE customer_id = %s", (customer_id,))
        if row and row["customer_name"] == "Walk-in Customer":
            raise ValueError("The default 'Walk-in Customer' cannot be deleted.")
        try:
            self.db.execute("DELETE FROM customers WHERE customer_id = %s", (customer_id,))
        except IntegrityError as exc:
            raise ValueError(
                "Cannot delete this customer because sales invoices are recorded under them."
            ) from exc

    def get_purchase_history(self, customer_id: int) -> list[dict[str, Any]]:
        sales = self.db.fetch_all(
            """
            SELECT s.sale_id, s.invoice_no, s.sale_date, s.subtotal, s.discount,
                   s.total, s.paid_amount, u.full_name AS cashier_name,
                   COUNT(sd.detail_id) AS item_count
            FROM sales s
            JOIN users u ON u.user_id = s.user_id
            LEFT JOIN sale_details sd ON sd.sale_id = s.sale_id
            WHERE s.customer_id = %s
            GROUP BY s.sale_id, s.invoice_no, s.sale_date, s.subtotal, s.discount,
                     s.total, s.paid_amount, u.full_name
            ORDER BY s.sale_date DESC
            """,
            (customer_id,),
        )
        return sales
