"""MySQL database connection manager and transaction helper."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

import mysql.connector
from mysql.connector import Error as MySQLError
from mysql.connector.connection import MySQLConnection

from config.settings import DatabaseConfig, load_db_config


class DatabaseError(Exception):
    """Domain-level wrapper around MySQL connectivity and query errors."""


class DatabaseManager:
    """Provides safe parameterized MySQL connections and atomic transactions."""

    def __init__(self, config: DatabaseConfig | None = None) -> None:
        self._override_config = config

    @property
    def config(self) -> DatabaseConfig:
        return self._override_config if self._override_config is not None else load_db_config()

    def get_connection(self, autocommit: bool = True) -> MySQLConnection:
        cfg = self.config
        try:
            conn = mysql.connector.connect(
                host=cfg.host,
                port=cfg.port,
                user=cfg.user,
                password=cfg.password,
                database=cfg.database,
                autocommit=autocommit,
                charset="utf8mb4",
                collation="utf8mb4_unicode_ci",
                connection_timeout=5,
            )
            return conn
        except MySQLError as exc:
            raise DatabaseError(f"Could not connect to MySQL database '{cfg.database}': {exc}") from exc

    def test_connection(self, config: DatabaseConfig | None = None) -> tuple[bool, str]:
        """Verify connectivity with either the provided or active DatabaseConfig."""
        cfg = config or self.config
        conn: MySQLConnection | None = None
        try:
            conn = mysql.connector.connect(
                host=cfg.host,
                port=cfg.port,
                user=cfg.user,
                password=cfg.password,
                database=cfg.database,
                connection_timeout=5,
            )
            cursor = conn.cursor()
            cursor.execute("SELECT 1")
            cursor.fetchone()
            cursor.close()
            return True, f"Connected to '{cfg.database}' at {cfg.host}:{cfg.port}."
        except MySQLError as exc:
            return False, str(exc)
        finally:
            if conn is not None and conn.is_connected():
                conn.close()

    @contextmanager
    def connection(self, autocommit: bool = True) -> Iterator[MySQLConnection]:
        conn = self.get_connection(autocommit=autocommit)
        try:
            yield conn
        finally:
            if conn.is_connected():
                conn.close()

    @contextmanager
    def transaction(self) -> Iterator[tuple[MySQLConnection, Any]]:
        """Execute multiple SQL statements atomically; roll back automatically on any error."""
        conn = self.get_connection(autocommit=False)
        cursor = conn.cursor(dictionary=True)
        try:
            yield conn, cursor
            conn.commit()
        except Exception:
            if conn.is_connected():
                conn.rollback()
            raise
        finally:
            cursor.close()
            if conn.is_connected():
                conn.close()

    def fetch_all(self, query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self.connection(autocommit=True) as conn:
            cursor = conn.cursor(dictionary=True)
            try:
                cursor.execute(query, params)
                return list(cursor.fetchall())
            finally:
                cursor.close()

    def fetch_one(self, query: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        with self.connection(autocommit=True) as conn:
            cursor = conn.cursor(dictionary=True)
            try:
                cursor.execute(query, params)
                return cursor.fetchone()
            finally:
                cursor.close()

    def execute(self, query: str, params: tuple[Any, ...] = ()) -> int:
        with self.connection(autocommit=True) as conn:
            cursor = conn.cursor()
            try:
                cursor.execute(query, params)
                return int(cursor.lastrowid or cursor.rowcount)
            finally:
                cursor.close()


# Shared default instance used across services
db = DatabaseManager()
