"""Global smooth floating dropdown enhancer for all QComboBox widgets.

Works 100% natively on a single click without swallowing MouseButtonPress:
1. Disables Qt.UIEffect.UI_AnimateCombo / UI_AnimateMenu globally.
2. On MouseButtonPress (when popup is closed), pre-styles the container and
   sets opacity=0.0, then returns False so Qt's native C++ mousePressEvent
   manages popupTimer, single-click open, and click-outside close cleanly.
3. On container Show, aligns 4px below synchronously and runs one clean
   85ms fade-in (zero 1-frame flash, zero double-click bug).
"""

from __future__ import annotations

from typing import Any

from PyQt6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QPoint,
    QPropertyAnimation,
    QRect,
    QSize,
    Qt,
)
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QListView,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidget,
)

from services.branding_service import ThemeTokens, branding_service


def _active_tokens(widget: QWidget) -> ThemeTokens:
    win = widget.window()
    user = getattr(win, "user", None)
    uid = getattr(user, "user_id", None) if user is not None else None
    return branding_service.get_effective_tokens(uid)


class _SmoothComboItemDelegate(QStyledItemDelegate):
    """Paints solid, theme-matched rounded dropdown rows with an active checkmark."""

    def __init__(self, combo: QComboBox, parent: QObject | None = None) -> None:
        super().__init__(parent or combo)
        self._combo = combo

    def sizeHint(self, option: QStyleOptionViewItem, index: Any) -> QSize:
        base = super().sizeHint(option, index)
        return QSize(max(base.width() + 34, self._combo.width() - 10, 140), 36)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: Any) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        tokens = _active_tokens(self._combo)
        card_bg = QColor(tokens.card_bg)
        accent = QColor(tokens.primary)
        text_color = QColor(tokens.text_primary)

        painter.fillRect(option.rect, card_bg)

        rect: QRect = option.rect.adjusted(4, 2, -4, -2)
        is_hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        is_selected_item = index.row() == self._combo.currentIndex()
        is_highlighted = bool(option.state & QStyle.StateFlag.State_Selected)

        if is_hovered or is_highlighted:
            bg = QColor(accent)
            bg.setAlpha(34 if tokens.mode == "light" else 56)
            path = QPainterPath()
            path.addRoundedRect(float(rect.x()), float(rect.y()), float(rect.width()), float(rect.height()), 7.0, 7.0)
            painter.fillPath(path, bg)
            draw_text_color = accent if is_selected_item else text_color
        elif is_selected_item:
            bg = QColor(accent)
            bg.setAlpha(20 if tokens.mode == "light" else 36)
            path = QPainterPath()
            path.addRoundedRect(float(rect.x()), float(rect.y()), float(rect.width()), float(rect.height()), 7.0, 7.0)
            painter.fillPath(path, bg)
            draw_text_color = accent
        else:
            draw_text_color = text_color

        font = QFont(option.font)
        font.setPointSize(10)
        font.setWeight(QFont.Weight.DemiBold if is_selected_item else QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(draw_text_color)

        text_rect = rect.adjusted(10, 0, -28, 0)
        text = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        elided = painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, text_rect.width())
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, elided)

        if is_selected_item:
            cx = rect.right() - 16
            cy = rect.center().y()
            pen = QPen(accent, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.drawLine(cx - 4, cy, cx - 1, cy + 3)
            painter.drawLine(cx - 1, cy + 3, cx + 5, cy - 4)

        painter.restore()


class _SmoothComboController(QObject):
    """Non-invasive observer that pre-themes & fades in Qt's native combo popup on a single click."""

    def __init__(self, combo: QComboBox, view: QListView, container: QWidget) -> None:
        super().__init__(combo)
        self._combo = combo
        self._view = view
        self._container = container
        self._anim: QPropertyAnimation | None = None

    def _apply_theme(self) -> None:
        tokens = _active_tokens(self._combo)
        self._container.setStyleSheet(
            f"background-color: {tokens.card_bg}; "
            f"border: 1px solid {tokens.border}; "
            f"border-radius: 10px;"
        )
        self._view.setStyleSheet(
            f"QListView#smoothComboView {{"
            f"  background-color: {tokens.card_bg};"
            f"  color: {tokens.text_primary};"
            f"  border: none;"
            f"  border-radius: 9px;"
            f"  padding: 4px;"
            f"  outline: none;"
            f"}}"
        )

    def _align_popup(self) -> None:
        bottom_left = self._combo.mapToGlobal(QPoint(0, self._combo.height()))
        target_y = bottom_left.y() + 4
        screen = self._combo.screen()
        if screen is not None:
            avail = screen.availableGeometry()
            if target_y + self._container.height() > avail.bottom():
                top_left = self._combo.mapToGlobal(QPoint(0, 0))
                target_y = max(avail.top(), top_left.y() - self._container.height() - 4)
        self._container.move(bottom_left.x(), target_y)

    def _start_fade_in(self) -> None:
        if self._anim is not None:
            self._anim.stop()
        self._container.setWindowOpacity(0.0)
        self._anim = QPropertyAnimation(self._container, b"windowOpacity", self)
        self._anim.setDuration(85)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.start()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self._combo:
            # Prepare styling & opacity=0.0 BEFORE Qt's native press handler shows the popup,
            # and NEVER swallow the event so single-click & popupTimer work natively.
            if event.type() == QEvent.Type.MouseButtonPress and not self._container.isVisible():
                self._apply_theme()
                self._container.setWindowOpacity(0.0)
        elif watched is self._container:
            if event.type() == QEvent.Type.Show:
                self._apply_theme()
                self._align_popup()
                self._start_fade_in()
            elif event.type() == QEvent.Type.Hide:
                if self._anim is not None:
                    self._anim.stop()
                self._container.setWindowOpacity(1.0)
        return False


def enhance_combo(combo: QComboBox) -> None:
    """Upgrade a single QComboBox with a single-click, flicker-free floating popup."""
    if combo.property("_smooth_enhanced"):
        return
    combo.setProperty("_smooth_enhanced", True)

    app = QApplication.instance()
    if app is not None:
        app.setEffectEnabled(Qt.UIEffect.UI_AnimateCombo, False)
        app.setEffectEnabled(Qt.UIEffect.UI_AnimateMenu, False)

    view = QListView(combo)
    view.setObjectName("smoothComboView")
    view.setFrameShape(QFrame.Shape.NoFrame)
    view.setMouseTracking(True)
    view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    view.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
    view.setSpacing(1)
    view.setItemDelegate(_SmoothComboItemDelegate(combo, view))
    combo.setView(view)
    combo.setMaxVisibleItems(10)

    container = view.window()
    if container is not None and container is not combo.window():
        container.setWindowFlags(
            Qt.WindowType.Popup
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
        )
        container.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        if container.layout() is not None:
            container.layout().setContentsMargins(1, 1, 1, 1)
            container.layout().setSpacing(0)

        ctrl = _SmoothComboController(combo, view, container)
        combo.installEventFilter(ctrl)
        container.installEventFilter(ctrl)
        combo.setProperty("_smooth_controller", ctrl)


def enhance_all_combos(root: QWidget) -> None:
    """Apply smooth floating popup styling to every QComboBox inside root."""
    for combo in root.findChildren(QComboBox):
        enhance_combo(combo)
