# NovaMart POS — Mini Mart POS & Inventory Management System (Version 1)

A modern, customizable desktop Point of Sale (POS) and Inventory Management application built with **Python 3.12**, **PyQt6**, **Qt Designer (`.ui`)**, **MySQL 8.0**, **Matplotlib**, and a **White-Label Branding & Per-User Color Theme Service**.

---

## Key Features

### Core Modules (100-Point Exam Rubric)
1. **Login & User Management**
   - Secure `bcrypt` one-way password hashing (never plain text or reversible encryption).
   - **Admin** and **Cashier** roles enforced in both sidebar navigation and service layer.
   - Admin can create users, edit roles/names, reset passwords, and activate/deactivate accounts.
2. **Live Dashboard**
   - Real-time MySQL KPIs: Today's Sales, Total Revenue, Total Products, Low-Stock Alerts, Customers.
   - Interactive **Matplotlib** Weekly / Monthly Sales area chart + Stock by Category donut chart (both re-color live when themes change).
   - Recent Transactions table (double-click any row to preview/print its receipt).
3. **Product Management**
   - Full CRUD with unique barcode enforcement, category/supplier assignment, cost & selling price validation, stock level badges, and image upload.
   - Live search by name or barcode and filter by category (read-only for Cashier).
4. **Category & Supplier Management** (Admin only)
   - Full CRUD + search with linked product counts and referential-integrity protection (`ON DELETE RESTRICT`).
5. **Customer Management**
   - Register/update customers, search by name/phone/address, and view complete per-customer purchase history with full receipt inspection.
6. **Inventory Management**
   - Atomic **Stock-In** (supplier restocking) and **Stock-Out** adjustments with negative-stock prevention, low-stock warning banner, and full movement audit log.
7. **Point of Sale (POS)**
   - Barcode scanner support (press `Enter` to add immediately) + searchable product table.
   - Interactive cart with inline `-` / `+` / `×` controls, default `Walk-in Customer` (switchable or quick-create), fixed `$` or `%` discount toggle, quick-cash buttons, and live change calculation.
   - **Single MySQL database transaction** (`SELECT ... FOR UPDATE`) saving `sales`, `sale_details` (with `unit_cost` snapshot), deducting `products.stock_qty`, and logging `stock_transactions` (`OUT`), rolling back cleanly on any error.
   - Formatted **Receipt Preview Dialog** with **Print** and **Save as PDF**.
8. **Reports & Exports** (Admin only)
   - Daily Sales, Monthly Sales, Sales by Date Range (with profit calculated from recorded `unit_cost`), Best-Selling Products, Current Inventory Valuation, and Low-Stock Alert reports.
   - Export to **CSV**, **Excel (`.xlsx`)**, and **PDF**.

### White-Label Branding & Per-User Theme Service (Version 1 Highlight)
- **Brand Studio (`Brand & Settings`)**: Change the POS/Store Name, Tagline, Store Address, Phone, Receipt Footer, Currency Symbol, Low-Stock Threshold, and Store Logo — applied **live without restarting** across the window title, sidebar, dashboard, and receipts.
- **Per-User Color & Name Customization**: Click **Customize Theme** in the top bar (available to both Admin and Cashier) to pick from **7 curated themes** (*Midnight Teal*, *Royal Violet*, *Ocean Cobalt*, *Warm Espresso*, *Rose Studio*, *Emerald Classic*, *Obsidian Dark*) or custom hex colors (`QColorDialog`), switch Light/Dark mode, and personalize your Display Name and POS Header Name per user.

---

## Project Structure

```text
mini_mart_pos/
├── main.py                      # Entry point, QSS theme init, DB check, Login -> MainWindow
├── requirements.txt             # Python dependencies
├── .env.example                 # MySQL credentials template (copy to .env)
├── config/
│   ├── database.py              # Parameterized MySQL connection & transaction manager
│   └── settings.py              # Loads .env and operational JSON settings
├── models/                      # Domain dataclasses (User, Product, Category, Supplier, Customer, Sale, Stock)
├── services/                    # Business logic, SQL queries, and BrandingService
├── ui/                          # Genuine Qt Designer .ui files loaded via PyQt6.uic.loadUi()
├── logic/                       # PyQt6 page controllers and reusable widgets (charts, receipt, customizer)
├── resources/                   # style_template.qss, style.qss, SVG icons, uploaded images
├── database/
│   └── minimart.sql             # Complete 8-table schema, constraints, and sample data
├── tests/
│   └── test_validation.py       # Automated validation test suite
└── docs/screenshots/            # Application screenshots
```

---

## Installation & Setup

### 1. Import the MySQL Database
Run `database/minimart.sql` in **MySQL Workbench** or via CLI:
```bash
mysql -u root -p < database/minimart.sql
```
This creates `minimart_db` with all 8 required tables, constraints, 2 users, 5 categories, 5 suppliers, 11 customers, 35 products, and recent sample sales.

### 2. Configure Database Credentials (`.env`)
Copy `.env.example` to `.env` and fill in your local MySQL credentials:
```env
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=root
DB_PASSWORD=your_mysql_password
DB_NAME=minimart_db
```
*(You can also configure and test `.env` directly inside the app via **Login -> Database Settings** or **Brand & Settings**.)*

### 3. Create Virtual Environment & Install Dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 4. Run the Application
```powershell
.\.venv\Scripts\python.exe main.py
```

### 5. Demo Accounts
| Role | Username | Password | Access |
|---|---|---|---|
| **Admin** | `admin` | `admin123` | Full access to all 10 modules + Brand Studio & Settings |
| **Cashier** | `cashier` | `cashier123` | Dashboard, Sales/POS, Customers, Products (read-only), Stock (read-only), Personal Theme Customizer |

---

## Running Automated Validation Tests
```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_validation.py -v
```
Tests verify:
1. Valid login (`bcrypt`), invalid credential rejection, and Cashier permission blocking.
2. Duplicate barcode rejection.
3. Insufficient stock rejection (Inventory Stock-Out & POS checkout).
4. Exact exam checkout totals (`Milk x2 + Coffee x3 + Bread x2 + Water x4 = $15.00 - $1.00 = $14.00`), stock deduction, and `OUT` stock movement logging.
5. Full MySQL transaction rollback on mid-checkout failure.
6. Profit calculation reports and CSV/Excel exports.
7. Store branding & per-user theme switching service.
