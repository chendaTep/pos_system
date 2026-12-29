"""Product catalog CRUD, barcode validation, and image storage service."""

from __future__ import annotations

import shutil
import uuid
from decimal import Decimal, InvalidOperation
from pathlib import Path

from mysql.connector import IntegrityError

from config.database import DatabaseManager, db as default_db
from config.settings import BASE_DIR, UPLOADS_DIR
from models.product import Product
from models.user import User
from services.auth_service import AuthService


class DuplicateBarcodeError(ValueError):
    """Raised when attempting to save a product with an already-used barcode."""


class ProductService:
    def __init__(self, db_manager: DatabaseManager = default_db) -> None:
        self.db = db_manager

    @staticmethod
    def _row_to_product(r: dict) -> Product:
        return Product(
            product_id=int(r["product_id"]),
            barcode=r["barcode"],
            product_name=r["product_name"],
            category_id=int(r["category_id"]),
            supplier_id=int(r["supplier_id"]),
            cost_price=Decimal(str(r["cost_price"])),
            selling_price=Decimal(str(r["selling_price"])),
            stock_qty=int(r["stock_qty"]),
            image=r.get("image") or "",
            category_name=r.get("category_name") or "",
            supplier_name=r.get("supplier_name") or "",
        )

    def list_products(
        self,
        search: str = "",
        category_id: int | None = None,
        only_in_stock: bool = False,
    ) -> list[Product]:
        clauses = ["(p.product_name LIKE %s OR p.barcode LIKE %s)"]
        like = f"%{search.strip()}%"
        params: list = [like, like]

        if category_id is not None and category_id > 0:
            clauses.append("p.category_id = %s")
            params.append(category_id)
        if only_in_stock:
            clauses.append("p.stock_qty > 0")

        where_sql = " AND ".join(clauses)
        rows = self.db.fetch_all(
            f"""
            SELECT p.product_id, p.barcode, p.product_name, p.category_id, p.supplier_id,
                   p.cost_price, p.selling_price, p.stock_qty, COALESCE(p.image, '') AS image,
                   c.category_name, s.supplier_name
            FROM products p
            JOIN categories c ON c.category_id = p.category_id
            JOIN suppliers s ON s.supplier_id = p.supplier_id
            WHERE {where_sql}
            ORDER BY p.product_name ASC
            """,
            tuple(params),
        )
        return [self._row_to_product(r) for r in rows]

    def get_by_id(self, product_id: int) -> Product | None:
        row = self.db.fetch_one(
            """
            SELECT p.product_id, p.barcode, p.product_name, p.category_id, p.supplier_id,
                   p.cost_price, p.selling_price, p.stock_qty, COALESCE(p.image, '') AS image,
                   c.category_name, s.supplier_name
            FROM products p
            JOIN categories c ON c.category_id = p.category_id
            JOIN suppliers s ON s.supplier_id = p.supplier_id
            WHERE p.product_id = %s
            """,
            (product_id,),
        )
        return self._row_to_product(row) if row else None

    def get_by_barcode(self, barcode: str) -> Product | None:
        clean = (barcode or "").strip()
        if not clean:
            return None
        row = self.db.fetch_one(
            """
            SELECT p.product_id, p.barcode, p.product_name, p.category_id, p.supplier_id,
                   p.cost_price, p.selling_price, p.stock_qty, COALESCE(p.image, '') AS image,
                   c.category_name, s.supplier_name
            FROM products p
            JOIN categories c ON c.category_id = p.category_id
            JOIN suppliers s ON s.supplier_id = p.supplier_id
            WHERE p.barcode = %s
            """,
            (clean,),
        )
        return self._row_to_product(row) if row else None

    @staticmethod
    def _parse_decimal(value: str | float | Decimal, label: str) -> Decimal:
        try:
            d = Decimal(str(value)).quantize(Decimal("0.01"))
        except (InvalidOperation, ValueError) as exc:
            raise ValueError(f"{label} must be a valid number.") from exc
        if d < Decimal("0.00"):
            raise ValueError(f"{label} cannot be negative.")
        return d

    @staticmethod
    def _validate_fields(
        barcode: str,
        product_name: str,
        category_id: int,
        supplier_id: int,
        cost_price: str | float | Decimal,
        selling_price: str | float | Decimal,
        stock_qty: int,
    ) -> tuple[str, str, int, int, Decimal, Decimal, int]:
        c_barcode = barcode.strip()
        c_name = product_name.strip()
        if not c_barcode:
            raise ValueError("Barcode is required.")
        if not c_name:
            raise ValueError("Product name is required.")
        if not category_id or category_id <= 0:
            raise ValueError("Please select a valid category.")
        if not supplier_id or supplier_id <= 0:
            raise ValueError("Please select a valid supplier.")

        d_cost = ProductService._parse_decimal(cost_price, "Purchase (cost) price")
        d_sell = ProductService._parse_decimal(selling_price, "Selling price")
        if d_sell <= Decimal("0.00"):
            raise ValueError("Selling price must be greater than zero.")
        if int(stock_qty) < 0:
            raise ValueError("Stock quantity cannot be negative.")
        return c_barcode, c_name, int(category_id), int(supplier_id), d_cost, d_sell, int(stock_qty)

    @staticmethod
    def save_product_image(src_path: str) -> str:
        if not src_path:
            return ""
        src = Path(src_path)
        if not src.exists():
            return src_path
        # Already stored inside workspace
        try:
            rel = src.resolve().relative_to(BASE_DIR.resolve())
            return str(rel).replace("\\", "/")
        except ValueError:
            pass
        UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        dest_name = f"prod_{uuid.uuid4().hex[:10]}{src.suffix.lower()}"
        dest = UPLOADS_DIR / dest_name
        shutil.copy2(src, dest)
        return str(dest.relative_to(BASE_DIR)).replace("\\", "/")

    def create_product(
        self,
        acting_user: User,
        barcode: str,
        product_name: str,
        category_id: int,
        supplier_id: int,
        cost_price: str | float | Decimal,
        selling_price: str | float | Decimal,
        stock_qty: int,
        image: str = "",
    ) -> int:
        AuthService.require_admin(acting_user)
        c_bc, c_name, cat_id, sup_id, d_cost, d_sell, qty = self._validate_fields(
            barcode, product_name, category_id, supplier_id, cost_price, selling_price, stock_qty
        )
        existing = self.db.fetch_one("SELECT product_id FROM products WHERE barcode = %s", (c_bc,))
        if existing:
            raise DuplicateBarcodeError(f"Barcode '{c_bc}' already exists for another product.")

        saved_img = self.save_product_image(image) if image else ""
        try:
            with self.db.transaction() as (_, cursor):
                cursor.execute(
                    """
                    INSERT INTO products
                        (barcode, product_name, category_id, supplier_id, cost_price, selling_price, stock_qty, image)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (c_bc, c_name, cat_id, sup_id, d_cost, d_sell, qty, saved_img),
                )
                product_id = int(cursor.lastrowid)
                if qty > 0:
                    cursor.execute(
                        """
                        INSERT INTO stock_transactions (product_id, user_id, transaction_type, quantity, reference)
                        VALUES (%s, %s, 'IN', %s, %s)
                        """,
                        (product_id, acting_user.user_id, qty, "INITIAL-PRODUCT-STOCK"),
                    )
                return product_id
        except IntegrityError as exc:
            if getattr(exc, "errno", None) == 1062:
                raise DuplicateBarcodeError(f"Barcode '{c_bc}' already exists.") from exc
            raise ValueError(f"Database constraint error: {exc}") from exc

    def update_product(
        self,
        acting_user: User,
        product_id: int,
        barcode: str,
        product_name: str,
        category_id: int,
        supplier_id: int,
        cost_price: str | float | Decimal,
        selling_price: str | float | Decimal,
        stock_qty: int,
        image: str = "",
    ) -> None:
        AuthService.require_admin(acting_user)
        c_bc, c_name, cat_id, sup_id, d_cost, d_sell, qty = self._validate_fields(
            barcode, product_name, category_id, supplier_id, cost_price, selling_price, stock_qty
        )
        dup = self.db.fetch_one(
            "SELECT product_id FROM products WHERE barcode = %s AND product_id <> %s",
            (c_bc, product_id),
        )
        if dup:
            raise DuplicateBarcodeError(f"Barcode '{c_bc}' is already used by another product.")

        saved_img = self.save_product_image(image) if image else ""
        try:
            self.db.execute(
                """
                UPDATE products
                SET barcode = %s, product_name = %s, category_id = %s, supplier_id = %s,
                    cost_price = %s, selling_price = %s, stock_qty = %s, image = %s
                WHERE product_id = %s
                """,
                (c_bc, c_name, cat_id, sup_id, d_cost, d_sell, qty, saved_img, product_id),
            )
        except IntegrityError as exc:
            if getattr(exc, "errno", None) == 1062:
                raise DuplicateBarcodeError(f"Barcode '{c_bc}' already exists.") from exc
            raise ValueError(f"Database constraint error: {exc}") from exc

    def delete_product(self, acting_user: User, product_id: int) -> None:
        AuthService.require_admin(acting_user)
        try:
            self.db.execute("DELETE FROM products WHERE product_id = %s", (product_id,))
        except IntegrityError as exc:
            raise ValueError(
                "Cannot delete this product because it is linked to existing sales or stock history."
            ) from exc
