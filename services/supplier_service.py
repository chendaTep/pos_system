"""Supplier management service."""

from __future__ import annotations

import re

from mysql.connector import IntegrityError

from config.database import DatabaseManager, db as default_db
from models.supplier import Supplier
from models.user import User
from services.auth_service import AuthService

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class SupplierService:
    def __init__(self, db_manager: DatabaseManager = default_db) -> None:
        self.db = db_manager

    def list_suppliers(self, search: str = "") -> list[Supplier]:
        like = f"%{search.strip()}%"
        rows = self.db.fetch_all(
            """
            SELECT s.supplier_id, s.supplier_name, s.phone,
                   COALESCE(s.email, '') AS email,
                   COALESCE(s.address, '') AS address,
                   COUNT(p.product_id) AS product_count
            FROM suppliers s
            LEFT JOIN products p ON p.supplier_id = s.supplier_id
            WHERE s.supplier_name LIKE %s OR s.phone LIKE %s OR COALESCE(s.email, '') LIKE %s
            GROUP BY s.supplier_id, s.supplier_name, s.phone, s.email, s.address
            ORDER BY s.supplier_name ASC
            """,
            (like, like, like),
        )
        return [
            Supplier(
                supplier_id=int(r["supplier_id"]),
                supplier_name=r["supplier_name"],
                phone=r["phone"],
                email=r["email"],
                address=r["address"],
                product_count=int(r["product_count"]),
            )
            for r in rows
        ]

    @staticmethod
    def _validate(name: str, phone: str, email: str) -> tuple[str, str, str]:
        c_name = name.strip()
        c_phone = phone.strip()
        c_email = email.strip()
        if not c_name:
            raise ValueError("Supplier name is required.")
        if not c_phone:
            raise ValueError("Supplier phone number is required.")
        if c_email and not EMAIL_RE.match(c_email):
            raise ValueError("Please enter a valid email address.")
        return c_name, c_phone, c_email

    def create_supplier(
        self,
        acting_user: User,
        name: str,
        phone: str,
        email: str = "",
        address: str = "",
    ) -> int:
        AuthService.require_admin(acting_user)
        c_name, c_phone, c_email = self._validate(name, phone, email)
        return self.db.execute(
            """
            INSERT INTO suppliers (supplier_name, phone, email, address)
            VALUES (%s, %s, %s, %s)
            """,
            (c_name, c_phone, c_email, address.strip()),
        )

    def update_supplier(
        self,
        acting_user: User,
        supplier_id: int,
        name: str,
        phone: str,
        email: str = "",
        address: str = "",
    ) -> None:
        AuthService.require_admin(acting_user)
        c_name, c_phone, c_email = self._validate(name, phone, email)
        self.db.execute(
            """
            UPDATE suppliers
            SET supplier_name = %s, phone = %s, email = %s, address = %s
            WHERE supplier_id = %s
            """,
            (c_name, c_phone, c_email, address.strip(), supplier_id),
        )

    def delete_supplier(self, acting_user: User, supplier_id: int) -> None:
        AuthService.require_admin(acting_user)
        try:
            self.db.execute("DELETE FROM suppliers WHERE supplier_id = %s", (supplier_id,))
        except IntegrityError as exc:
            raise ValueError(
                "Cannot delete this supplier because products are linked to it. "
                "Reassign those products first."
            ) from exc
