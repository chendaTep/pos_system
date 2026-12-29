"""Product domain model."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass
class Product:
    product_id: int
    barcode: str
    product_name: str
    category_id: int
    supplier_id: int
    cost_price: Decimal
    selling_price: Decimal
    stock_qty: int
    image: str = ""
    category_name: str = ""
    supplier_name: str = ""

    @property
    def margin(self) -> Decimal:
        return self.selling_price - self.cost_price
