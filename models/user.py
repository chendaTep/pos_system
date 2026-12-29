"""User domain model."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class User:
    user_id: int
    username: str
    full_name: str
    role: str
    is_active: bool = True

    @property
    def is_admin(self) -> bool:
        return self.role.lower() == "admin"

    @property
    def is_cashier(self) -> bool:
        return self.role.lower() == "cashier"
