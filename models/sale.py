"""Sales and POS cart domain models."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal


@dataclass
class CartItem:
    product_id: int
    barcode: str
    product_name: str
    unit_price: Decimal
    unit_cost: Decimal
    available_stock: int
    quantity: int = 1
    image: str = ""

    @property
    def line_total(self) -> Decimal:
        return (self.unit_price * Decimal(self.quantity)).quantize(Decimal("0.01"))


@dataclass
class SaleDetail:
    detail_id: int
    sale_id: int
    product_id: int
    product_name: str
    quantity: int
    unit_price: Decimal
    unit_cost: Decimal
    line_total: Decimal


@dataclass
class Sale:
    sale_id: int
    invoice_no: str
    customer_id: int
    customer_name: str
    user_id: int
    cashier_name: str
    sale_date: datetime
    subtotal: Decimal
    discount: Decimal
    total: Decimal
    paid_amount: Decimal
    details: list[SaleDetail] = field(default_factory=list)

    @property
    def change_amount(self) -> Decimal:
        diff = self.paid_amount - self.total
        return diff if diff > Decimal("0.00") else Decimal("0.00")
