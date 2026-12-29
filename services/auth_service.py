"""Authentication and role-based user management service."""

from __future__ import annotations

import bcrypt
from mysql.connector import IntegrityError

from config.database import DatabaseManager, db as default_db
from models.user import User


class AuthError(Exception):
    """Raised when authentication or authorization fails."""


class PermissionDeniedError(AuthError):
    """Raised when a non-Admin user invokes an Admin-only operation."""


class AuthService:
    VALID_ROLES = ("Admin", "Cashier")

    def __init__(self, db_manager: DatabaseManager = default_db) -> None:
        self.db = db_manager

    @staticmethod
    def hash_password(plain_password: str) -> str:
        if not plain_password or len(plain_password) < 4:
            raise ValueError("Password must be at least 4 characters long.")
        hashed = bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt(rounds=12))
        return hashed.decode("utf-8")

    @staticmethod
    def verify_password(plain_password: str, password_hash: str) -> bool:
        if not plain_password or not password_hash:
            return False
        try:
            return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
        except ValueError:
            return False

    @staticmethod
    def require_admin(acting_user: User | None) -> None:
        if acting_user is None or not acting_user.is_admin:
            raise PermissionDeniedError("Administrator privileges are required for this action.")

    def authenticate(self, username: str, password: str) -> User:
        clean_user = (username or "").strip()
        if not clean_user or not password:
            raise AuthError("Please enter both username and password.")

        row = self.db.fetch_one(
            """
            SELECT user_id, username, password_hash, full_name, role, is_active
            FROM users
            WHERE username = %s
            """,
            (clean_user,),
        )
        if not row or not self.verify_password(password, row["password_hash"]):
            raise AuthError("Invalid username or password.")

        if not bool(row["is_active"]):
            raise AuthError("This user account has been deactivated. Contact an administrator.")

        return User(
            user_id=int(row["user_id"]),
            username=row["username"],
            full_name=row["full_name"],
            role=row["role"],
            is_active=bool(row["is_active"]),
        )

    def list_users(self, acting_user: User, search: str = "") -> list[User]:
        self.require_admin(acting_user)
        like = f"%{search.strip()}%"
        rows = self.db.fetch_all(
            """
            SELECT user_id, username, full_name, role, is_active
            FROM users
            WHERE username LIKE %s OR full_name LIKE %s OR role LIKE %s
            ORDER BY user_id ASC
            """,
            (like, like, like),
        )
        return [
            User(
                user_id=int(r["user_id"]),
                username=r["username"],
                full_name=r["full_name"],
                role=r["role"],
                is_active=bool(r["is_active"]),
            )
            for r in rows
        ]

    def create_user(
        self,
        acting_user: User,
        username: str,
        password: str,
        full_name: str,
        role: str,
        is_active: bool = True,
    ) -> int:
        self.require_admin(acting_user)
        clean_user = username.strip()
        clean_name = full_name.strip()
        if not clean_user:
            raise ValueError("Username is required.")
        if not clean_name:
            raise ValueError("Full name is required.")
        if role not in self.VALID_ROLES:
            raise ValueError(f"Role must be one of: {', '.join(self.VALID_ROLES)}.")

        pw_hash = self.hash_password(password)
        try:
            return self.db.execute(
                """
                INSERT INTO users (username, password_hash, full_name, role, is_active)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (clean_user, pw_hash, clean_name, role, 1 if is_active else 0),
            )
        except IntegrityError as exc:
            raise ValueError(f"Username '{clean_user}' already exists.") from exc

    def update_user(
        self,
        acting_user: User,
        user_id: int,
        full_name: str,
        role: str,
        is_active: bool,
        new_password: str | None = None,
    ) -> None:
        self.require_admin(acting_user)
        clean_name = full_name.strip()
        if not clean_name:
            raise ValueError("Full name is required.")
        if role not in self.VALID_ROLES:
            raise ValueError(f"Role must be one of: {', '.join(self.VALID_ROLES)}.")
        if acting_user.user_id == user_id and not is_active:
            raise ValueError("You cannot deactivate your own currently logged-in account.")

        if new_password and new_password.strip():
            pw_hash = self.hash_password(new_password.strip())
            self.db.execute(
                """
                UPDATE users
                SET full_name = %s, role = %s, is_active = %s, password_hash = %s
                WHERE user_id = %s
                """,
                (clean_name, role, 1 if is_active else 0, pw_hash, user_id),
            )
        else:
            self.db.execute(
                """
                UPDATE users
                SET full_name = %s, role = %s, is_active = %s
                WHERE user_id = %s
                """,
                (clean_name, role, 1 if is_active else 0, user_id),
            )

    def set_user_active(self, acting_user: User, user_id: int, is_active: bool) -> None:
        self.require_admin(acting_user)
        if acting_user.user_id == user_id and not is_active:
            raise ValueError("You cannot deactivate your own currently logged-in account.")
        self.db.execute(
            "UPDATE users SET is_active = %s WHERE user_id = %s",
            (1 if is_active else 0, user_id),
        )

    def update_own_display_name(self, acting_user: User, full_name: str) -> User:
        """Allow any logged-in user to personalize their own display name."""
        clean_name = full_name.strip()
        if not clean_name:
            raise ValueError("Display name cannot be empty.")
        self.db.execute(
            "UPDATE users SET full_name = %s WHERE user_id = %s",
            (clean_name, acting_user.user_id),
        )
        acting_user.full_name = clean_name
        return acting_user
