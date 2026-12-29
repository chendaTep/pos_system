"""Customer domain model."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass
class Customer:
    customer_id: int
    customer_name: str
    phone: str = ""
    address: str = ""
    total_orders: int = 0
    total_spent: Decimal = Decimal("0.00")
