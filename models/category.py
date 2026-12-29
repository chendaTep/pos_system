"""Category domain model."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Category:
    category_id: int
    category_name: str
    description: str = ""
    product_count: int = 0
