"""White-label Branding & Per-User Color Theme Service.

Allows changing the POS store name, tagline, contact details, logo,
and color theme globally OR per logged-in user (Admin, Cashier, etc.)
with live QSS generation and instant Matplotlib chart color syncing.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from config.settings import BRANDING_PATH, RESOURCES_DIR, UPLOADS_DIR

STYLE_TEMPLATE_PATH = RESOURCES_DIR / "style_template.qss"


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    c = hex_color.strip().lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    if len(c) != 6:
        return (13, 148, 136)
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def _rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{max(0, min(255, r)):02X}{max(0, min(255, g)):02X}{max(0, min(255, b)):02X}"


def mix_hex(hex_a: str, hex_b: str, ratio_b: float) -> str:
    """Blend hex_a towards hex_b by ratio_b (0.0 .. 1.0)."""
    ra, ga, ba = _hex_to_rgb(hex_a)
    rb, gb, bb = _hex_to_rgb(hex_b)
    t = max(0.0, min(1.0, ratio_b))
    return _rgb_to_hex(
        round(ra + (rb - ra) * t),
        round(ga + (gb - ga) * t),
        round(ba + (bb - ba) * t),
    )


def darken(hex_color: str, amount: float = 0.14) -> str:
    return mix_hex(hex_color, "#000000", amount)


def lighten(hex_color: str, amount: float = 0.85) -> str:
    return mix_hex(hex_color, "#FFFFFF", amount)


@dataclass
class ThemePreset:
    preset_id: str
    name: str
    description: str
    sidebar_bg: str
    primary: str
    secondary: str
    mode: str = "light"  # "light" or "dark"


THEME_PRESETS: dict[str, ThemePreset] = {
    "midnight_teal": ThemePreset(
        preset_id="midnight_teal",
        name="Midnight Teal (Default)",
        description="Modern charcoal-indigo sidebar with vibrant teal & indigo accents",
        sidebar_bg="#111827",
        primary="#0D9488",
        secondary="#4F46E5",
        mode="light",
    ),
    "royal_violet": ThemePreset(
        preset_id="royal_violet",
        name="Royal Violet",
        description="Deep plum sidebar with electric violet & sky accents",
        sidebar_bg="#1E1B4B",
        primary="#7C3AED",
        secondary="#0EA5E9",
        mode="light",
    ),
    "ocean_cobalt": ThemePreset(
        preset_id="ocean_cobalt",
        name="Ocean Cobalt",
        description="Deep marine sidebar with crisp ocean blue & cyan accents",
        sidebar_bg="#0C192C",
        primary="#0284C7",
        secondary="#06B6D4",
        mode="light",
    ),
    "amber_espresso": ThemePreset(
        preset_id="amber_espresso",
        name="Warm Espresso",
        description="Rich coffee-house dark sidebar with warm amber & rust accents",
        sidebar_bg="#1C1917",
        primary="#D97706",
        secondary="#EA580C",
        mode="light",
    ),
    "rose_studio": ThemePreset(
        preset_id="rose_studio",
        name="Rose Studio",
        description="Charcoal slate sidebar with modern rose-coral & violet accents",
        sidebar_bg="#18181B",
        primary="#E11D48",
        secondary="#8B5CF6",
        mode="light",
    ),
    "emerald_classic": ThemePreset(
        preset_id="emerald_classic",
        name="Emerald Classic",
        description="Classic navy sidebar with emerald green & royal blue accents",
        sidebar_bg="#0F172A",
        primary="#059669",
        secondary="#2563EB",
        mode="light",
    ),
    "obsidian_dark": ThemePreset(
        preset_id="obsidian_dark",
        name="Obsidian Dark",
        description="Full dark mode interface with glowing teal & indigo highlights",
        sidebar_bg="#090D16",
        primary="#14B8A6",
        secondary="#6366F1",
        mode="dark",
    ),
}


@dataclass
class ThemeTokens:
    preset_id: str
    mode: str
    sidebar_bg: str
    sidebar_hover: str
    sidebar_text: str
    sidebar_muted: str
    primary: str
    primary_hover: str
    primary_soft: str
    secondary: str
    secondary_hover: str
    secondary_soft: str
    canvas_bg: str
    card_bg: str
    card_alt_bg: str
    border: str
    text_primary: str
    text_secondary: str
    text_muted: str
    input_bg: str
    table_header_bg: str
    table_alt_bg: str
    table_hover_bg: str
    danger: str
    danger_soft: str
    warning: str
    warning_soft: str
    success: str
    success_soft: str
    chart_palette: list[str]


def compute_tokens(
    sidebar_bg: str,
    primary: str,
    secondary: str,
    mode: str = "light",
    preset_id: str = "custom",
) -> ThemeTokens:
    is_dark = mode.lower() == "dark"
    if is_dark:
        canvas_bg = "#0F172A"
        card_bg = "#1E293B"
        card_alt_bg = "#253349"
        border = "#334155"
        text_primary = "#F8FAFC"
        text_secondary = "#CBD5E1"
        text_muted = "#94A3B8"
        input_bg = "#0F172A"
        table_header_bg = "#172033"
        table_alt_bg = "#243247"
        table_hover_bg = mix_hex("#1E293B", primary, 0.18)
        primary_soft = mix_hex("#1E293B", primary, 0.24)
        secondary_soft = mix_hex("#1E293B", secondary, 0.24)
        danger_soft = "#451A1A"
        warning_soft = "#452E10"
        success_soft = "#103A2A"
    else:
        canvas_bg = "#F1F5F9"
        card_bg = "#FFFFFF"
        card_alt_bg = "#F8FAFC"
        border = "#E2E8F0"
        text_primary = "#0F172A"
        text_secondary = "#334155"
        text_muted = "#64748B"
        input_bg = "#FFFFFF"
        table_header_bg = "#F8FAFC"
        table_alt_bg = "#FAFBFD"
        table_hover_bg = mix_hex("#FFFFFF", primary, 0.08)
        primary_soft = lighten(primary, 0.87)
        secondary_soft = lighten(secondary, 0.87)
        danger_soft = "#FEE2E2"
        warning_soft = "#FEF3C7"
        success_soft = "#DCFCE7"

    chart_palette = [
        primary,
        secondary,
        "#06B6D4",
        "#F59E0B",
        "#8B5CF6",
        "#EC4899",
    ]

    return ThemeTokens(
        preset_id=preset_id,
        mode="dark" if is_dark else "light",
        sidebar_bg=sidebar_bg,
        sidebar_hover=mix_hex(sidebar_bg, "#FFFFFF", 0.10),
        sidebar_text="#F8FAFC",
        sidebar_muted="#94A3B8",
        primary=primary,
        primary_hover=darken(primary, 0.14),
        primary_soft=primary_soft,
        secondary=secondary,
        secondary_hover=darken(secondary, 0.14),
        secondary_soft=secondary_soft,
        canvas_bg=canvas_bg,
        card_bg=card_bg,
        card_alt_bg=card_alt_bg,
        border=border,
        text_primary=text_primary,
        text_secondary=text_secondary,
        text_muted=text_muted,
        input_bg=input_bg,
        table_header_bg=table_header_bg,
        table_alt_bg=table_alt_bg,
        table_hover_bg=table_hover_bg,
        danger="#DC2626",
        danger_soft=danger_soft,
        warning="#D97706",
        warning_soft=warning_soft,
        success="#16A34A",
        success_soft=success_soft,
        chart_palette=chart_palette,
    )


DEFAULT_BRANDING: dict[str, Any] = {
    "store": {
        "app_name": "NovaMart POS",
        "tagline": "Smart retail point-of-sale & live inventory suite.",
        "store_address": "No. 168 Norodom Blvd, Phnom Penh",
        "store_phone": "+855 23 990 128",
        "logo_path": "",
        "currency_symbol": "$",
        "receipt_footer": "Thank you for shopping at NovaMart! Please come again.",
        "low_stock_threshold": 10,
        "theme": {
            "preset_id": "midnight_teal",
            "sidebar_bg": "#111827",
            "primary": "#0D9488",
            "secondary": "#4F46E5",
            "mode": "light",
        },
    },
    "user_profiles": {
        # Keyed by str(user_id):
        # { "use_store_default": False, "custom_app_name": "", "preset_id": ..., "sidebar_bg": ..., "primary": ..., "secondary": ..., "mode": ... }
    },
}


class BrandingService:
    """Manages store-wide white-label branding and per-user theme customization."""

    def __init__(self, path: Path | None = None) -> None:
        self._path = path or BRANDING_PATH
        self._listeners: list[Any] = []

    def subscribe(self, callback: Any) -> None:
        if callback not in self._listeners:
            self._listeners.append(callback)

    def unsubscribe(self, callback: Any) -> None:
        if callback in self._listeners:
            self._listeners.remove(callback)

    def notify_changed(self) -> None:
        for cb in list(self._listeners):
            try:
                cb()
            except RuntimeError:
                self._listeners.remove(cb)

    def _load_raw(self) -> dict[str, Any]:
        data = json.loads(json.dumps(DEFAULT_BRANDING))
        if self._path.exists():
            try:
                loaded = json.loads(self._path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    if isinstance(loaded.get("store"), dict):
                        store_theme = loaded["store"].get("theme")
                        data["store"].update(loaded["store"])
                        if isinstance(store_theme, dict):
                            merged_theme = dict(DEFAULT_BRANDING["store"]["theme"])
                            merged_theme.update(store_theme)
                            data["store"]["theme"] = merged_theme
                    if isinstance(loaded.get("user_profiles"), dict):
                        data["user_profiles"] = loaded["user_profiles"]
            except (OSError, json.JSONDecodeError):
                pass
        return data

    def _save_raw(self, data: dict[str, Any]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def get_store_branding(self) -> dict[str, Any]:
        return self._load_raw()["store"]

    def save_store_branding(self, updates: dict[str, Any]) -> dict[str, Any]:
        data = self._load_raw()
        theme_updates = updates.pop("theme", None)
        data["store"].update(updates)
        if isinstance(theme_updates, dict):
            data["store"]["theme"].update(theme_updates)
        self._save_raw(data)
        self.notify_changed()
        return data["store"]

    def get_user_profile(self, user_id: int | None) -> dict[str, Any]:
        data = self._load_raw()
        store_theme = data["store"]["theme"]
        default_profile = {
            "use_store_default": True,
            "custom_app_name": "",
            "preset_id": store_theme["preset_id"],
            "sidebar_bg": store_theme["sidebar_bg"],
            "primary": store_theme["primary"],
            "secondary": store_theme["secondary"],
            "mode": store_theme["mode"],
        }
        if user_id is None:
            return default_profile
        saved = data["user_profiles"].get(str(user_id))
        if isinstance(saved, dict):
            default_profile.update(saved)
        return default_profile

    def save_user_profile(self, user_id: int, profile: dict[str, Any]) -> dict[str, Any]:
        data = self._load_raw()
        existing = self.get_user_profile(user_id)
        existing.update(profile)
        data["user_profiles"][str(user_id)] = existing
        self._save_raw(data)
        self.notify_changed()
        return existing

    def get_effective_app_name(self, user_id: int | None = None) -> str:
        store_name = str(self.get_store_branding().get("app_name") or "NovaMart POS").strip()
        if user_id is not None:
            prof = self.get_user_profile(user_id)
            custom_name = str(prof.get("custom_app_name") or "").strip()
            if custom_name:
                return custom_name
        return store_name or "NovaMart POS"

    def get_effective_tokens(self, user_id: int | None = None) -> ThemeTokens:
        store = self.get_store_branding()
        theme = dict(store["theme"])
        if user_id is not None:
            prof = self.get_user_profile(user_id)
            if not prof.get("use_store_default", True):
                theme = {
                    "preset_id": prof.get("preset_id", "custom"),
                    "sidebar_bg": prof.get("sidebar_bg", theme["sidebar_bg"]),
                    "primary": prof.get("primary", theme["primary"]),
                    "secondary": prof.get("secondary", theme["secondary"]),
                    "mode": prof.get("mode", theme["mode"]),
                }
        return compute_tokens(
            sidebar_bg=theme["sidebar_bg"],
            primary=theme["primary"],
            secondary=theme["secondary"],
            mode=theme.get("mode", "light"),
            preset_id=theme.get("preset_id", "custom"),
        )

    def save_logo_image(self, src_path: str) -> str:
        src = Path(src_path)
        if not src.exists():
            raise FileNotFoundError(f"Logo file not found: {src_path}")
        UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        dest = UPLOADS_DIR / f"store_logo{src.suffix.lower()}"
        shutil.copy2(src, dest)
        rel = str(dest.relative_to(RESOURCES_DIR.parent)).replace("\\", "/")
        return rel

    def _generate_control_icons(self, tokens: ThemeTokens) -> dict[str, str]:
        """Generate theme-tinted SVG icons for spinbox +/- buttons, dropdowns, and checkboxes."""
        ctrl_dir = RESOURCES_DIR / "icons" / "controls"
        ctrl_dir.mkdir(parents=True, exist_ok=True)
        suffix = "dark" if tokens.mode == "dark" else "light"
        primary_tag = tokens.primary.lstrip("#").lower()

        svgs = {
            f"spin_plus_{suffix}_{primary_tag}.svg": (
                f'<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12">'
                f'<path d="M6 2.2v7.6M2.2 6h7.6" stroke="{tokens.primary}" stroke-width="1.9" '
                f'stroke-linecap="round"/></svg>'
            ),
            f"spin_minus_{suffix}_{primary_tag}.svg": (
                f'<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12">'
                f'<path d="M2.2 6h7.6" stroke="{tokens.text_secondary}" stroke-width="1.9" '
                f'stroke-linecap="round"/></svg>'
            ),
            f"chevron_down_{suffix}.svg": (
                f'<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12">'
                f'<path d="M2.6 4.3L6 7.7l3.4-3.4" fill="none" stroke="{tokens.text_secondary}" '
                f'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>'
            ),
            "check_white.svg": (
                '<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12">'
                '<path d="M2.3 6.3l2.4 2.4 5-5.2" fill="none" stroke="#FFFFFF" '
                'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
            ),
        }

        paths: dict[str, str] = {}
        for filename, content in svgs.items():
            fpath = ctrl_dir / filename
            if not fpath.exists() or fpath.read_text(encoding="utf-8") != content:
                fpath.write_text(content, encoding="utf-8")
            posix = fpath.resolve().as_posix()
            if filename.startswith("spin_plus_"):
                paths["SPIN_PLUS_ICON"] = posix
            elif filename.startswith("spin_minus_"):
                paths["SPIN_MINUS_ICON"] = posix
            elif filename.startswith("chevron_down_"):
                paths["CHEVRON_DOWN_ICON"] = posix
            elif filename.startswith("check_white"):
                paths["CHECK_ICON"] = posix
        return paths

    def build_stylesheet(self, user_id: int | None = None) -> str:
        tokens = self.get_effective_tokens(user_id)
        if not STYLE_TEMPLATE_PATH.exists():
            return ""
        qss = STYLE_TEMPLATE_PATH.read_text(encoding="utf-8")
        icon_paths = self._generate_control_icons(tokens)
        replacements = {
            "{{SIDEBAR_BG}}": tokens.sidebar_bg,
            "{{SIDEBAR_HOVER}}": tokens.sidebar_hover,
            "{{SIDEBAR_TEXT}}": tokens.sidebar_text,
            "{{SIDEBAR_MUTED}}": tokens.sidebar_muted,
            "{{PRIMARY}}": tokens.primary,
            "{{PRIMARY_HOVER}}": tokens.primary_hover,
            "{{PRIMARY_SOFT}}": tokens.primary_soft,
            "{{SECONDARY}}": tokens.secondary,
            "{{SECONDARY_HOVER}}": tokens.secondary_hover,
            "{{SECONDARY_SOFT}}": tokens.secondary_soft,
            "{{CANVAS_BG}}": tokens.canvas_bg,
            "{{CARD_BG}}": tokens.card_bg,
            "{{CARD_ALT_BG}}": tokens.card_alt_bg,
            "{{BORDER}}": tokens.border,
            "{{TEXT_PRIMARY}}": tokens.text_primary,
            "{{TEXT_SECONDARY}}": tokens.text_secondary,
            "{{TEXT_MUTED}}": tokens.text_muted,
            "{{INPUT_BG}}": tokens.input_bg,
            "{{TABLE_HEADER_BG}}": tokens.table_header_bg,
            "{{TABLE_ALT_BG}}": tokens.table_alt_bg,
            "{{TABLE_HOVER_BG}}": tokens.table_hover_bg,
            "{{DANGER}}": tokens.danger,
            "{{DANGER_SOFT}}": tokens.danger_soft,
            "{{WARNING}}": tokens.warning,
            "{{WARNING_SOFT}}": tokens.warning_soft,
            "{{SUCCESS}}": tokens.success,
            "{{SUCCESS_SOFT}}": tokens.success_soft,
            "{{SPIN_PLUS_ICON}}": icon_paths["SPIN_PLUS_ICON"],
            "{{SPIN_MINUS_ICON}}": icon_paths["SPIN_MINUS_ICON"],
            "{{CHEVRON_DOWN_ICON}}": icon_paths["CHEVRON_DOWN_ICON"],
            "{{CHECK_ICON}}": icon_paths["CHECK_ICON"],
        }
        for key, value in replacements.items():
            qss = qss.replace(key, value)
        return qss


branding_service = BrandingService()
