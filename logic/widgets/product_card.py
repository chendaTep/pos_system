"""Visual touchscreen-style POS product card widget and cached rounded image loader."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPixmap
from PyQt6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
)

from config.settings import BASE_DIR
from models.product import Product
from services.branding_service import branding_service

_PIXMAP_CACHE: dict[tuple[str, int, int, int], QPixmap] = {}


def clear_product_image_cache() -> None:
    _PIXMAP_CACHE.clear()


def _round_pixmap(src: QPixmap, width: int, height: int, radius: int) -> QPixmap:
    canvas = QPixmap(width, height)
    canvas.fill(Qt.GlobalColor.transparent)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    clip = QPainterPath()
    clip.addRoundedRect(0.0, 0.0, float(width), float(height), float(radius), float(radius))
    painter.setClipPath(clip)
    painter.fillRect(0, 0, width, height, QColor("#FFFFFF"))

    scaled = src.scaled(
        width - 8,
        height - 8,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    x = (width - scaled.width()) // 2
    y = (height - scaled.height()) // 2
    painter.drawPixmap(x, y, scaled)
    painter.end()
    return canvas


def _placeholder_pixmap(label: str, width: int, height: int, radius: int) -> QPixmap:
    canvas = QPixmap(width, height)
    canvas.fill(Qt.GlobalColor.transparent)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    clip = QPainterPath()
    clip.addRoundedRect(0.0, 0.0, float(width), float(height), float(radius), float(radius))
    painter.fillPath(clip, QColor("#E2E8F0"))

    initials = "".join(w[0].upper() for w in label.split()[:2]) or "P"
    font = QFont("Segoe UI", max(11, width // 5), QFont.Weight.Bold)
    painter.setFont(font)
    painter.setPen(QColor("#475569"))
    painter.drawText(0, 0, width, height, Qt.AlignmentFlag.AlignCenter, initials)
    painter.end()
    return canvas


def get_product_pixmap(
    image_rel: str,
    width: int,
    height: int,
    radius: int = 10,
    fallback_name: str = "P",
) -> QPixmap:
    key = (image_rel or f"__placeholder__:{fallback_name}", width, height, radius)
    cached = _PIXMAP_CACHE.get(key)
    if cached is not None:
        return cached

    pix: QPixmap | None = None
    if image_rel:
        p = Path(image_rel)
        if not p.is_absolute():
            p = BASE_DIR / p
        if p.exists():
            loaded = QPixmap(str(p))
            if not loaded.isNull():
                pix = _round_pixmap(loaded, width, height, radius)

    if pix is None:
        pix = _placeholder_pixmap(fallback_name, width, height, radius)

    _PIXMAP_CACHE[key] = pix
    return pix


class ProductCardWidget(QFrame):
    """Clickable POS product card with studio photo, price, stock pill, and live cart badge.

    Left-click anywhere on the card adds +1 to cart; right-click subtracts -1.
    """

    add_requested = pyqtSignal(object)     # Product
    remove_requested = pyqtSignal(object)  # Product

    def __init__(
        self,
        product: Product,
        in_cart_qty: int = 0,
        currency: str = "$",
        low_stock_threshold: int = 10,
        user_id: int | None = None,
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        self.product = product
        self._in_cart_qty = in_cart_qty
        self._low_stock_threshold = low_stock_threshold
        self._user_id = user_id
        self._out_of_stock = product.stock_qty <= 0

        self.setObjectName("posProductCard")
        self.setProperty("productCard", True)
        self.setProperty("inCart", in_cart_qty > 0)
        self.setFixedSize(166, 206)
        self.setCursor(
            Qt.CursorShape.ForbiddenCursor
            if self._out_of_stock
            else Qt.CursorShape.PointingHandCursor
        )
        self.setToolTip(
            f"{product.product_name} ({product.barcode})\n"
            f"Price: {currency}{product.selling_price:.2f} | In Stock: {product.stock_qty}\n"
            "Left-click: +1 to cart   •   Right-click: −1 from cart"
            if not self._out_of_stock
            else f"{product.product_name} — Out of Stock"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)

        # Photo stage container (white rounded tile so studio product photos always look crisp)
        self.img_container = QFrame(self)
        self.img_container.setFixedSize(146, 108)
        self.img_container.setStyleSheet(
            "background-color: #FFFFFF; border-radius: 10px; border: 1px solid rgba(148,163,184,0.22);"
        )
        img_layout = QVBoxLayout(self.img_container)
        img_layout.setContentsMargins(0, 0, 0, 0)
        self.lbl_img = QLabel(self.img_container)
        self.lbl_img.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_img.setPixmap(
            get_product_pixmap(product.image, 144, 106, radius=9, fallback_name=product.product_name)
        )
        self.lbl_img.setStyleSheet("background: transparent; border: none;")
        img_layout.addWidget(self.lbl_img)
        layout.addWidget(self.img_container, 0, Qt.AlignmentFlag.AlignHCenter)

        # Floating top-right in-cart qty badge (e.g. "×2")
        self.lbl_cart_badge = QLabel("", self.img_container)
        self.lbl_cart_badge.setObjectName("cardCartBadge")
        self.lbl_cart_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_cart_badge.setVisible(False)

        # Floating Out-of-Stock pill overlay
        self.lbl_oos = QLabel("Out of Stock", self.img_container)
        self.lbl_oos.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_oos.setStyleSheet(
            "background-color: rgba(220, 38, 38, 0.92); color: #FFFFFF; "
            "border-radius: 6px; padding: 3px 8px; font-size: 11px; font-weight: 700; border: none;"
        )
        self.lbl_oos.adjustSize()
        self.lbl_oos.move(
            (self.img_container.width() - self.lbl_oos.width()) // 2,
            (self.img_container.height() - self.lbl_oos.height()) // 2,
        )
        self.lbl_oos.setVisible(self._out_of_stock)

        # Product name (2 lines max)
        self.lbl_name = QLabel(product.product_name, self)
        self.lbl_name.setWordWrap(True)
        self.lbl_name.setFixedHeight(36)
        self.lbl_name.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.lbl_name.setStyleSheet("font-size: 12.5px; font-weight: 700; background: transparent;")
        layout.addWidget(self.lbl_name)

        # Bottom row: Price + Stock badge
        bottom = QHBoxLayout()
        bottom.setContentsMargins(0, 0, 0, 0)
        bottom.setSpacing(6)

        self.lbl_price = QLabel(f"{currency}{product.selling_price:.2f}", self)
        self.lbl_price.setObjectName("cardPriceLabel")
        bottom.addWidget(self.lbl_price)
        bottom.addStretch()

        stock_text = "0 left" if self._out_of_stock else f"{product.stock_qty} left"
        self.lbl_stock = QLabel(stock_text, self)
        if self._out_of_stock:
            self.lbl_stock.setProperty("role", "pillDanger")
        elif product.stock_qty <= low_stock_threshold:
            self.lbl_stock.setProperty("role", "pillWarning")
        else:
            self.lbl_stock.setProperty("role", "pillSuccess")
        self.lbl_stock.setStyleSheet("font-size: 10.5px; padding: 2px 7px;")
        bottom.addWidget(self.lbl_stock)
        layout.addLayout(bottom)

        if self._out_of_stock:
            eff = QGraphicsOpacityEffect(self)
            eff.setOpacity(0.55)
            self.setGraphicsEffect(eff)

        self.set_cart_qty(in_cart_qty)

    def set_cart_qty(self, qty: int) -> None:
        self._in_cart_qty = qty
        self.setProperty("inCart", qty > 0)
        self.style().unpolish(self)
        self.style().polish(self)

        if qty > 0:
            tokens = branding_service.get_effective_tokens(self._user_id)
            self.lbl_cart_badge.setText(f"×{qty}")
            self.lbl_cart_badge.setStyleSheet(
                f"background-color: {tokens.primary}; color: #FFFFFF; border: 2px solid #FFFFFF; "
                f"border-radius: 11px; padding: 1px 8px; font-size: 11.5px; font-weight: 800;"
            )
            self.lbl_cart_badge.adjustSize()
            badge_w = max(self.lbl_cart_badge.width(), 30)
            self.lbl_cart_badge.setFixedSize(badge_w, 24)
            self.lbl_cart_badge.move(self.img_container.width() - badge_w - 6, 6)
            self.lbl_cart_badge.setVisible(True)
            self.lbl_cart_badge.raise_()
        else:
            self.lbl_cart_badge.setVisible(False)

    def mousePressEvent(self, event: Any) -> None:
        if self._out_of_stock:
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self.add_requested.emit(self.product)
        elif event.button() == Qt.MouseButton.RightButton:
            self.remove_requested.emit(self.product)
        super().mousePressEvent(event)
