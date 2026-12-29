"""Visual clickable Theme Swatch Card Picker replacing the plain Theme Preset dropdown."""

from __future__ import annotations

from typing import Any

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from services.branding_service import THEME_PRESETS, ThemePreset


class _ThemeSwatchCard(QFrame):
    clicked = pyqtSignal(str)

    def __init__(self, preset: ThemePreset, parent: Any = None) -> None:
        super().__init__(parent)
        self.preset = preset
        self._selected = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setObjectName("themeSwatchCard")
        self.setMinimumHeight(70)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)

        # 3-color preview bar (Sidebar + Primary + Secondary)
        swatch_row = QHBoxLayout()
        swatch_row.setSpacing(4)
        for color, stretch in ((preset.sidebar_bg, 3), (preset.primary, 2), (preset.secondary, 1)):
            chip = QFrame(self)
            chip.setFixedHeight(14)
            chip.setStyleSheet(
                f"background-color: {color}; border-radius: 4px; border: 1px solid rgba(148,163,184,0.28);"
            )
            swatch_row.addWidget(chip, stretch)
        layout.addLayout(swatch_row)

        # Name + Light/Dark badge
        bottom = QHBoxLayout()
        bottom.setSpacing(6)
        short_name = preset.name.replace(" (Default)", "")
        self.lbl_name = QLabel(short_name, self)
        self.lbl_name.setStyleSheet("font-size: 12px; font-weight: 700; background: transparent;")
        bottom.addWidget(self.lbl_name, 1)

        mode_text = "Dark" if preset.mode == "dark" else "Light"
        self.lbl_mode = QLabel(mode_text, self)
        badge_bg = "rgba(15, 23, 42, 0.72)" if preset.mode == "dark" else "rgba(148, 163, 184, 0.22)"
        badge_fg = "#CBD5E1" if preset.mode == "dark" else "#64748B"
        self.lbl_mode.setStyleSheet(
            f"background-color: {badge_bg}; color: {badge_fg}; border-radius: 5px; "
            f"padding: 1px 6px; font-size: 10px; font-weight: 700;"
        )
        bottom.addWidget(self.lbl_mode)
        layout.addLayout(bottom)

        self._apply_card_style()

    def set_selected(self, selected: bool) -> None:
        self._selected = selected
        self._apply_card_style()

    def _apply_card_style(self) -> None:
        if self._selected:
            self.setStyleSheet(
                f"QFrame#themeSwatchCard {{"
                f"  border: 2px solid {self.preset.primary};"
                f"  border-radius: 10px;"
                f"  background-color: rgba(13, 148, 136, 0.08);"
                f"}}"
            )
        else:
            self.setStyleSheet(
                f"QFrame#themeSwatchCard {{"
                f"  border: 1px solid rgba(148, 163, 184, 0.35);"
                f"  border-radius: 10px;"
                f"  background-color: transparent;"
                f"}}"
                f"QFrame#themeSwatchCard:hover {{"
                f"  border: 1.5px solid {self.preset.primary};"
                f"}}"
            )

    def mousePressEvent(self, event: Any) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.preset.preset_id)
        super().mousePressEvent(event)


class ThemeSwatchPicker(QWidget):
    """Responsive grid of clickable visual color theme swatch cards."""

    preset_selected = pyqtSignal(str)

    def __init__(self, columns: int = 3, parent: Any = None) -> None:
        super().__init__(parent)
        self._cards: dict[str, _ThemeSwatchCard] = {}
        self._selected_id: str = "midnight_teal"

        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)

        for idx, (pid, preset) in enumerate(THEME_PRESETS.items()):
            card = _ThemeSwatchCard(preset, self)
            card.clicked.connect(self._on_card_clicked)
            self._cards[pid] = card
            grid.addWidget(card, idx // columns, idx % columns)

    def _on_card_clicked(self, preset_id: str) -> None:
        self.set_selected(preset_id)
        self.preset_selected.emit(preset_id)

    def set_selected(self, preset_id: str) -> None:
        self._selected_id = preset_id
        for pid, card in self._cards.items():
            card.set_selected(pid == preset_id)

    def current_preset_id(self) -> str:
        return self._selected_id if self._selected_id in self._cards else "custom"
