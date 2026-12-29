"""Automated validation test suite matching the exam's Minimum Validation Tests.

Covers:
1. Valid login (Admin & Cashier) + incorrect login rejection + role enforcement
2. Duplicate barcode rejection & price validation
3. Insufficient stock rejection (both Stock-Out and POS checkout)
4. Exact exam checkout calculation ($15.00 - $1.00 = $14.00) & stock deduction + movement log
5. Atomic transaction rollback on mid-checkout failure (zero orphan sales/details, stock unchanged)
6. Reports profit calculation & CSV/Excel export
7. White-label Branding & Per-User Theme customization service
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from config.database import db
from models.sale import CartItem
from services.auth_service import AuthError, AuthService, PermissionDeniedError
from services.branding_service import BrandingService
from services.product_service import DuplicateBarcodeError, ProductService
from services.report_service import ReportService
from services.sale_service import SaleService
from services.stock_service import InsufficientStockError, StockService


@pytest.fixture(scope="module")
def admin_user():
    auth = AuthService(db)
    return auth.authenticate("admin", "admin123")


@pytest.fixture(scope="module")
def cashier_user():
    auth = AuthService(db)
    return auth.authenticate("cashier", "cashier123")


def test_01_authentication_and_roles(admin_user, cashier_user):
    auth = AuthService(db)
    assert admin_user.is_admin
    assert cashier_user.is_cashier

    # Incorrect password must fail cleanly
    with pytest.raises(AuthError):
        auth.authenticate("admin", "wrong-password-123")

    # Unknown username must fail cleanly
    with pytest.raises(AuthError):
        auth.authenticate("ghost_user_999", "admin123")

    # Cashier must be blocked from Admin-only user management
    with pytest.raises(PermissionDeniedError):
        auth.list_users(cashier_user)


def test_02_duplicate_barcode_rejection(admin_user):
    ps = ProductService(db)
    unique_bc = f"TEST-BC-{uuid.uuid4().hex[:8]}"
    created_id = ps.create_product(
        admin_user,
        barcode=unique_bc,
        product_name="Test Validation Item",
        category_id=1,
        supplier_id=1,
        cost_price=Decimal("1.00"),
        selling_price=Decimal("2.00"),
        stock_qty=5,
    )
    try:
        # Attempting to insert the exact same barcode must raise DuplicateBarcodeError
        with pytest.raises(DuplicateBarcodeError):
            ps.create_product(
                admin_user,
                barcode=unique_bc,
                product_name="Duplicate Item",
                category_id=1,
                supplier_id=1,
                cost_price=Decimal("1.00"),
                selling_price=Decimal("2.50"),
                stock_qty=3,
            )
    finally:
        # Clean up test records safely
        db.execute("DELETE FROM stock_transactions WHERE product_id = %s", (created_id,))
        db.execute("DELETE FROM products WHERE product_id = %s", (created_id,))


def test_03_insufficient_stock_rejection(admin_user):
    ps = ProductService(db)
    ss = StockService(db)
    sale_svc = SaleService(db)

    milk = ps.get_by_barcode("8850001001")
    assert milk is not None
    too_many = milk.stock_qty + 500

    # Manual stock-out exceeding available qty must fail without creating negative stock
    with pytest.raises(InsufficientStockError):
        ss.record_stock_out(admin_user, milk.product_id, too_many, "TEST-OVERFLOW")

    # POS checkout exceeding available qty must fail
    item = CartItem(
        product_id=milk.product_id,
        barcode=milk.barcode,
        product_name=milk.product_name,
        unit_price=milk.selling_price,
        unit_cost=milk.cost_price,
        available_stock=milk.stock_qty,
        quantity=too_many,
    )
    with pytest.raises(InsufficientStockError):
        sale_svc.checkout(
            customer_id=1,
            user_id=admin_user.user_id,
            items=[item],
            discount_value=Decimal("0.00"),
            discount_mode="fixed",
            paid_amount=Decimal("99999.00"),
        )


def test_04_exam_checkout_totals_and_stock_deduction(cashier_user):
    """Exact checkout example from the exam document:
    Milk (2 x $1.50 = $3.00) + Coffee (3 x $2.50 = $7.50) + Bread (2 x $1.25 = $2.50) + Water (4 x $0.50 = $2.00)
    Subtotal = $15.00, Discount = $1.00, Grand Total = $14.00.
    """
    ps = ProductService(db)
    sale_svc = SaleService(db)

    milk = ps.get_by_barcode("8850001001")
    coffee = ps.get_by_barcode("8850002001")
    bread = ps.get_by_barcode("8850001002")
    water = ps.get_by_barcode("8850002002")
    assert all([milk, coffee, bread, water])

    before_stock = {
        milk.product_id: milk.stock_qty,
        coffee.product_id: coffee.stock_qty,
        bread.product_id: bread.stock_qty,
        water.product_id: water.stock_qty,
    }

    cart = [
        CartItem(milk.product_id, milk.barcode, milk.product_name, milk.selling_price, milk.cost_price, milk.stock_qty, 2),
        CartItem(coffee.product_id, coffee.barcode, coffee.product_name, coffee.selling_price, coffee.cost_price, coffee.stock_qty, 3),
        CartItem(bread.product_id, bread.barcode, bread.product_name, bread.selling_price, bread.cost_price, bread.stock_qty, 2),
        CartItem(water.product_id, water.barcode, water.product_name, water.selling_price, water.cost_price, water.stock_qty, 4),
    ]

    sub, disc, grand = sale_svc.calculate_totals(cart, Decimal("1.00"), "fixed")
    assert sub == Decimal("15.00")
    assert disc == Decimal("1.00")
    assert grand == Decimal("14.00")

    sale = sale_svc.checkout(
        customer_id=1,
        user_id=cashier_user.user_id,
        items=cart,
        discount_value=Decimal("1.00"),
        discount_mode="fixed",
        paid_amount=Decimal("20.00"),
    )
    try:
        assert sale.subtotal == Decimal("15.00")
        assert sale.discount == Decimal("1.00")
        assert sale.total == Decimal("14.00")
        assert sale.change_amount == Decimal("6.00")
        assert len(sale.details) == 4

        # Verify stock was accurately deducted in MySQL
        assert ps.get_by_id(milk.product_id).stock_qty == before_stock[milk.product_id] - 2
        assert ps.get_by_id(coffee.product_id).stock_qty == before_stock[coffee.product_id] - 3
        assert ps.get_by_id(bread.product_id).stock_qty == before_stock[bread.product_id] - 2
        assert ps.get_by_id(water.product_id).stock_qty == before_stock[water.product_id] - 4

        # Verify stock_transactions logged 4 OUT entries with invoice_no
        tx_rows = db.fetch_all(
            "SELECT * FROM stock_transactions WHERE reference = %s AND transaction_type = 'OUT'",
            (sale.invoice_no,),
        )
        assert len(tx_rows) == 4
    finally:
        # Restore database cleanly after validation test
        db.execute("DELETE FROM stock_transactions WHERE reference = %s", (sale.invoice_no,))
        db.execute("DELETE FROM sale_details WHERE sale_id = %s", (sale.sale_id,))
        db.execute("DELETE FROM sales WHERE sale_id = %s", (sale.sale_id,))
        for pid, orig_qty in before_stock.items():
            db.execute("UPDATE products SET stock_qty = %s WHERE product_id = %s", (orig_qty, pid))


def test_05_transaction_rollback_on_mid_checkout_error(admin_user):
    """Simulate a failure right after inserting the sales header; verify full MySQL rollback."""
    ps = ProductService(db)
    sale_svc = SaleService(db)

    milk = ps.get_by_barcode("8850001001")
    assert milk is not None
    orig_stock = milk.stock_qty
    orig_sales_count = db.fetch_one("SELECT COUNT(*) AS c FROM sales")["c"]

    def _boom(_sale_id: int) -> None:
        raise RuntimeError("Simulated database failure mid-checkout")

    cart = [
        CartItem(milk.product_id, milk.barcode, milk.product_name, milk.selling_price, milk.cost_price, milk.stock_qty, 2)
    ]
    with pytest.raises(RuntimeError, match="Simulated database failure"):
        sale_svc.checkout(
            customer_id=1,
            user_id=admin_user.user_id,
            items=cart,
            discount_value=Decimal("0.00"),
            discount_mode="fixed",
            paid_amount=Decimal("10.00"),
            _after_sale_insert_hook=_boom,
        )

    assert db.fetch_one("SELECT COUNT(*) AS c FROM sales")["c"] == orig_sales_count
    assert ps.get_by_id(milk.product_id).stock_qty == orig_stock


def test_06_reports_and_exports(tmp_path: Path):
    rep = ReportService(db)
    today = date.today()
    sales_rep = rep.sales_by_date_range(today - timedelta(days=30), today)
    assert sales_rep["raw_totals"]["count"] >= 1
    assert sales_rep["raw_totals"]["profit"] > Decimal("0.00")

    csv_file = rep.export_csv(tmp_path / "sales.csv", sales_rep["headers"], sales_rep["rows"])
    assert csv_file.exists() and csv_file.stat().st_size > 0

    xlsx_file = rep.export_excel(
        tmp_path / "sales.xlsx",
        sales_rep["title"],
        sales_rep["headers"],
        sales_rep["rows"],
        sales_rep["summary"],
    )
    assert xlsx_file.exists() and xlsx_file.stat().st_size > 0


def test_07_branding_and_per_user_theme_service(tmp_path: Path):
    svc = BrandingService(path=tmp_path / "branding.json")
    svc.save_store_branding({"app_name": "Sunrise Mart POS"})
    assert svc.get_effective_app_name() == "Sunrise Mart POS"

    # User 2 sets personal theme & custom header name while User 1 keeps Store Default
    svc.save_user_profile(
        2,
        {
            "use_store_default": False,
            "custom_app_name": "Dara Express Counter",
            "preset_id": "royal_violet",
            "sidebar_bg": "#1E1B4B",
            "primary": "#7C3AED",
            "secondary": "#0EA5E9",
            "mode": "dark",
        },
    )
    assert svc.get_effective_app_name(1) == "Sunrise Mart POS"
    assert svc.get_effective_app_name(2) == "Dara Express Counter"

    t1 = svc.get_effective_tokens(1)
    t2 = svc.get_effective_tokens(2)
    assert t1.primary == "#0D9488"
    assert t2.primary == "#7C3AED"
    assert t2.mode == "dark"

    qss = svc.build_stylesheet(2)
    assert "#7C3AED" in qss
    assert "#1E1B4B" in qss
