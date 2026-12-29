"""Supplier domain model."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Supplier:
    supplier_id: int
    supplier_name: str
    phone: str
    email: str = ""
    address: str = ""
    product_count: int = 0
