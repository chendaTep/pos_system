"""Application and database configuration loader.

Loads MySQL credentials from .env (never hardcoded in source code)
and persists non-secret store/UI preferences in config/app_settings.json.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dotenv import dotenv_values, load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"
ENV_EXAMPLE_PATH = BASE_DIR / ".env.example"
APP_SETTINGS_PATH = BASE_DIR / "config" / "app_settings.json"
BRANDING_PATH = BASE_DIR / "config" / "branding.json"
RESOURCES_DIR = BASE_DIR / "resources"
UI_DIR = BASE_DIR / "ui"
UPLOADS_DIR = RESOURCES_DIR / "images" / "uploads"

if ENV_PATH.exists():
    load_dotenv(ENV_PATH, override=False)


@dataclass
class DatabaseConfig:
    host: str = "127.0.0.1"
    port: int = 3306
    user: str = "root"
    password: str = ""
    database: str = "minimart_db"


def load_db_config() -> DatabaseConfig:
    """Read MySQL connection parameters from environment / .env file."""
    file_vals: dict[str, str | None] = {}
    if ENV_PATH.exists():
        file_vals = dotenv_values(ENV_PATH)

    def _get(key: str, default: str) -> str:
        env_val = os.getenv(key)
        if env_val is not None:
            return env_val
        f_val = file_vals.get(key)
        return f_val if f_val is not None else default

    port_str = _get("DB_PORT", "3306")
    try:
        port = int(port_str)
    except ValueError:
        port = 3306

    return DatabaseConfig(
        host=_get("DB_HOST", "127.0.0.1"),
        port=port,
        user=_get("DB_USER", "root"),
        password=_get("DB_PASSWORD", ""),
        database=_get("DB_NAME", "minimart_db"),
    )


def save_db_config(cfg: DatabaseConfig) -> None:
    """Persist MySQL connection parameters into .env and update os.environ."""
    lines = [
        "# Mini Mart POS Database Configuration",
        f"DB_HOST={cfg.host.strip()}",
        f"DB_PORT={int(cfg.port)}",
        f"DB_USER={cfg.user.strip()}",
        f"DB_PASSWORD={cfg.password}",
        f"DB_NAME={cfg.database.strip()}",
        "",
    ]
    ENV_PATH.write_text("\n".join(lines), encoding="utf-8")
    os.environ["DB_HOST"] = cfg.host.strip()
    os.environ["DB_PORT"] = str(int(cfg.port))
    os.environ["DB_USER"] = cfg.user.strip()
    os.environ["DB_PASSWORD"] = cfg.password
    os.environ["DB_NAME"] = cfg.database.strip()


DEFAULT_APP_SETTINGS: dict[str, Any] = {
    "low_stock_threshold": 10,
    "currency_symbol": "$",
    "receipt_footer": "Thank you for shopping with us! Please come again.",
}


def load_app_settings() -> dict[str, Any]:
    """Load store-level operational settings from config/app_settings.json."""
    settings = dict(DEFAULT_APP_SETTINGS)
    if APP_SETTINGS_PATH.exists():
        try:
            data = json.loads(APP_SETTINGS_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                settings.update(data)
        except (OSError, json.JSONDecodeError):
            pass
    return settings


def save_app_settings(data: dict[str, Any]) -> dict[str, Any]:
    """Save operational settings to config/app_settings.json."""
    merged = load_app_settings()
    merged.update(data)
    APP_SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    APP_SETTINGS_PATH.write_text(json.dumps(merged, indent=2), encoding="utf-8")
    return merged
