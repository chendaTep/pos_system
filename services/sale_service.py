"""Transactional Point of Sale (POS) checkout and sales history service."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable

from config.database import DatabaseManager, db as default_db
from models.sale import CartItem, Sale, SaleDetail
from services.stock_service import InsufficientStockError


def _money(val: Decimal | float | str) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class SaleService:
    def __init__(self, db_manager: DatabaseManager = default_db) -> None:
        self.db = db_manager

    @staticmethod
    def calculate_totals(
        items: list[CartItem],
        discount_value: Decimal | float | str = Decimal("0.00"),
        discount_mode: str = "fixed",  # "fixed" or "percent"
    ) -> tuple[Decimal, Decimal, Decimal]:
        """Return (subtotal, discount_amount, grand_total) with exact 2-decimal precision."""
        subtotal = sum((item.line_total for item in items), Decimal("0.00"))
        subtotal = _money(subtotal)
        raw_disc = _money(discount_value or Decimal("0.00"))
        if raw_disc < Decimal("0.00"):
            raise ValueError("Discount cannot be negative.")

        if discount_mode == "percent":
            if raw_disc > Decimal("100.00"):
                raise ValueError("Percentage discount cannot exceed 100%.")
            discount_amount = _money(subtotal * raw_disc / Decimal("100.00"))
        else:
            discount_amount = raw_disc

        if discount_amount > subtotal:
            raise ValueError("Discount cannot exceed the subtotal.")

        grand_total = _money(subtotal - discount_amount)
        return subtotal, discount_amount, grand_total

    @staticmethod
    def _generate_invoice_no(cursor: Any) -> str:
        today_str = datetime.now().strftime("%Y%m%d")
        prefix = f"INV-{today_str}-"
        cursor.execute(
            "SELECT invoice_no FROM sales WHERE invoice_no LIKE %s ORDER BY sale_id DESC LIMIT 1",
            (f"{prefix}%",),
        )
        row = cursor.fetchone()
        seq = 1
        if row and row.get("invoice_no"):
            try:
                seq = int(row["invoice_no"].split("-")[-1]) + 1
            except ValueError:
                seq = 1
        return f"{prefix}{seq:04d}"

    def checkout(
        self,
        customer_id: int,
        user_id: int,
        items: list[CartItem],
        discount_value: Decimal | float | str = Decimal("0.00"),
        discount_mode: str = "fixed",
        paid_amount: Decimal | float | str = Decimal("0.00"),
        _after_sale_insert_hook: Callable[[int], None] | None = None,
    ) -> Sale:
        """Atomically record a sale, its line details, stock deduction, and stock movement.

        All writes execute inside one MySQL transaction and roll back completely on any error.
        """
        if not items:
            raise ValueError("Shopping cart is empty. Add at least one product before checkout.")

        for item in items:
            if int(item.quantity) <= 0:
                raise ValueError(f"Quantity for '{item.product_name}' must be at least 1.")

        subtotal, discount_amount, grand_total = self.calculate_totals(items, discount_value, discount_mode)
        paid = _money(paid_amount)
        if paid < grand_total:
            raise ValueError(
                f"Amount paid (${paid:.2f}) is less than grand total (${grand_total:.2f})."
            )

        with self.db.transaction() as (_, cursor):
            # 1. Lock every involved product row and validate stock & live prices/costs
            locked_products: dict[int, dict[str, Any]] = {}
            for item in sorted(items, key=lambda x: x.product_id):
                cursor.execute(
                    """
                    SELECT product_id, product_name, cost_price, selling_price, stock_qty
                    FROM products
                    WHERE product_id = %s
                    FOR UPDATE
                    """,
                    (item.product_id,),
                )
                prow = cursor.fetchone()
                if not prow:
                    raise ValueError(f"Product ID {item.product_id} was not found.")
                avail = int(prow["stock_qty"])
                if item.quantity > avail:
                    raise InsufficientStockError(
                        f"Insufficient stock for '{prow['product_name']}': "
                        f"available {avail}, requested {item.quantity}."
                    )
                locked_products[item.product_id] = prow

            # Recompute totals using authoritative locked DB selling prices
            verified_items: list[tuple[CartItem, Decimal, Decimal, Decimal]] = []
            verified_subtotal = Decimal("0.00")
            for item in items:
                prow = locked_products[item.product_id]
                u_price = _money(prow["selling_price"])
                u_cost = _money(prow["cost_price"])
                l_total = _money(u_price * Decimal(item.quantity))
                verified_subtotal += l_total
                verified_items.append((item, u_price, u_cost, l_total))

            verified_subtotal = _money(verified_subtotal)
            if discount_mode == "percent":
                discount_amount = _money(verified_subtotal * _money(discount_value) / Decimal("100.00"))
            else:
                discount_amount = _money(discount_value)
            if discount_amount > verified_subtotal:
                raise ValueError("Discount cannot exceed the subtotal.")
            grand_total = _money(verified_subtotal - discount_amount)
            if paid < grand_total:
                raise ValueError(
                    f"Amount paid (${paid:.2f}) is less than grand total (${grand_total:.2f})."
                )

            # 2. Insert sale header
            invoice_no = self._generate_invoice_no(cursor)
            cursor.execute(
                """
                INSERT INTO sales (invoice_no, customer_id, user_id, subtotal, discount, total, paid_amount)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (invoice_no, int(customer_id), int(user_id), verified_subtotal, discount_amount, grand_total, paid),
            )
            sale_id = int(cursor.lastrowid)

            # Optional test hook for simulating mid-transaction failures to verify rollback
            if _after_sale_insert_hook is not None:
                _after_sale_insert_hook(sale_id)

            # 3. Insert sale_details, deduct stock, and log OUT stock_transactions
            for item, u_price, u_cost, l_total in verified_items:
                cursor.execute(
                    """
                    INSERT INTO sale_details (sale_id, product_id, quantity, unit_price, unit_cost, line_total)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (sale_id, item.product_id, int(item.quantity), u_price, u_cost, l_total),
                )
                cursor.execute(
                    """
                    UPDATE products
                    SET stock_qty = stock_qty - %s
                    WHERE product_id = %s AND stock_qty >= %s
                    """,
                    (int(item.quantity), item.product_id, int(item.quantity)),
                )
                if cursor.rowcount != 1:
                    raise InsufficientStockError(
                        f"Stock update conflict for '{item.product_name}'. Transaction rolled back."
                    )
                cursor.execute(
                    """
                    INSERT INTO stock_transactions (product_id, user_id, transaction_type, quantity, reference)
                    VALUES (%s, %s, 'OUT', %s, %s)
                    """,
                    (item.product_id, int(user_id), int(item.quantity), invoice_no),
                )

        sale = self.get_sale_by_id(sale_id)
        if sale is None:
            raise RuntimeError("Sale was saved but could not be reloaded.")
        return sale

    def get_sale_by_id(self, sale_id: int) -> Sale | None:
        header = self.db.fetch_one(
            """
            SELECT s.sale_id, s.invoice_no, s.customer_id, c.customer_name,
                   s.user_id, u.full_name AS cashier_name, s.sale_date,
                   s.subtotal, s.discount, s.total, s.paid_amount
            FROM sales s
            JOIN customers c ON c.customer_id = s.customer_id
            JOIN users u ON u.user_id = s.user_id
            WHERE s.sale_id = %s
            """,
            (sale_id,),
        )
        if not header:
            return None

        detail_rows = self.db.fetch_all(
            """
            SELECT sd.detail_id, sd.sale_id, sd.product_id, p.product_name,
                   sd.quantity, sd.unit_price, sd.unit_cost, sd.line_total
            FROM sale_details sd
            JOIN products p ON p.product_id = sd.product_id
            WHERE sd.sale_id = %s
            ORDER BY sd.detail_id ASC
            """,
            (sale_id,),
        )
        details = [
            SaleDetail(
                detail_id=int(d["detail_id"]),
                sale_id=int(d["sale_id"]),
                product_id=int(d["product_id"]),
                product_name=d["product_name"],
                quantity=int(d["quantity"]),
                unit_price=Decimal(str(d["unit_price"])),
                unit_cost=Decimal(str(d["unit_cost"])),
                line_total=Decimal(str(d["line_total"])),
            )
            for d in detail_rows
        ]
        return Sale(
            sale_id=int(header["sale_id"]),
            invoice_no=header["invoice_no"],
            customer_id=int(header["customer_id"]),
            customer_name=header["customer_name"],
            user_id=int(header["user_id"]),
            cashier_name=header["cashier_name"],
            sale_date=header["sale_date"],
            subtotal=Decimal(str(header["subtotal"])),
            discount=Decimal(str(header["discount"])),
            total=Decimal(str(header["total"])),
            paid_amount=Decimal(str(header["paid_amount"])),
            details=details,
        )

    def list_recent_sales(self, limit: int = 20, search: str = "") -> list[dict[str, Any]]:
        like = f"%{search.strip()}%"
        return self.db.fetch_all(
            """
            SELECT s.sale_id, s.invoice_no, c.customer_name, u.full_name AS cashier_name,
                   s.sale_date, s.subtotal, s.discount, s.total, s.paid_amount
            FROM sales s
            JOIN customers c ON c.customer_id = s.customer_id
            JOIN users u ON u.user_id = s.user_id
            WHERE s.invoice_no LIKE %s OR c.customer_name LIKE %s OR u.full_name LIKE %s
            ORDER BY s.sale_date DESC, s.sale_id DESC
            LIMIT %s
            """,
            (like, like, like, int(limit)),
        )
