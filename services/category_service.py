"""Category management service."""

from __future__ import annotations

from mysql.connector import IntegrityError

from config.database import DatabaseManager, db as default_db
from models.category import Category
from models.user import User
from services.auth_service import AuthService


class CategoryService:
    def __init__(self, db_manager: DatabaseManager = default_db) -> None:
        self.db = db_manager

    def list_categories(self, search: str = "") -> list[Category]:
        like = f"%{search.strip()}%"
        rows = self.db.fetch_all(
            """
            SELECT c.category_id, c.category_name, COALESCE(c.description, '') AS description,
                   COUNT(p.product_id) AS product_count
            FROM categories c
            LEFT JOIN products p ON p.category_id = c.category_id
            WHERE c.category_name LIKE %s OR COALESCE(c.description, '') LIKE %s
            GROUP BY c.category_id, c.category_name, c.description
            ORDER BY c.category_name ASC
            """,
            (like, like),
        )
        return [
            Category(
                category_id=int(r["category_id"]),
                category_name=r["category_name"],
                description=r["description"],
                product_count=int(r["product_count"]),
            )
            for r in rows
        ]

    def create_category(self, acting_user: User, name: str, description: str = "") -> int:
        AuthService.require_admin(acting_user)
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Category name is required.")
        try:
            return self.db.execute(
                "INSERT INTO categories (category_name, description) VALUES (%s, %s)",
                (clean_name, description.strip()),
            )
        except IntegrityError as exc:
            raise ValueError(f"Category '{clean_name}' already exists.") from exc

    def update_category(self, acting_user: User, category_id: int, name: str, description: str = "") -> None:
        AuthService.require_admin(acting_user)
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Category name is required.")
        try:
            self.db.execute(
                "UPDATE categories SET category_name = %s, description = %s WHERE category_id = %s",
                (clean_name, description.strip(), category_id),
            )
        except IntegrityError as exc:
            raise ValueError(f"Category '{clean_name}' already exists.") from exc

    def delete_category(self, acting_user: User, category_id: int) -> None:
        AuthService.require_admin(acting_user)
        try:
            self.db.execute("DELETE FROM categories WHERE category_id = %s", (category_id,))
        except IntegrityError as exc:
            raise ValueError(
                "Cannot delete this category because products are still assigned to it. "
                "Reassign those products first."
            ) from exc
