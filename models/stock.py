"""Stock transaction domain model."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass
class StockTransaction:
    stock_id: int
    product_id: int
    product_name: str
    barcode: str
    user_id: int
    username: str
    transaction_type: str  # 'IN' or 'OUT'
    quantity: int
    transaction_date: datetime
    reference: str = ""
