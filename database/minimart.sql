-- ============================================================================
-- Mini Mart POS & Inventory Management System
-- MySQL 8.0+ Relational Database Script (minimart_db)
-- ============================================================================

CREATE DATABASE IF NOT EXISTS minimart_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE minimart_db;

SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS stock_transactions;
DROP TABLE IF EXISTS sale_details;
DROP TABLE IF EXISTS sales;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS customers;
DROP TABLE IF EXISTS suppliers;
DROP TABLE IF EXISTS categories;
DROP TABLE IF EXISTS users;
SET FOREIGN_KEY_CHECKS = 1;

-- ----------------------------------------------------------------------------
-- 1. users
-- ----------------------------------------------------------------------------
CREATE TABLE users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(100) NOT NULL,
    role ENUM('Admin', 'Cashier') NOT NULL DEFAULT 'Cashier',
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 2. categories
-- ----------------------------------------------------------------------------
CREATE TABLE categories (
    category_id INT AUTO_INCREMENT PRIMARY KEY,
    category_name VARCHAR(100) NOT NULL UNIQUE,
    description TEXT
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 3. suppliers
-- ----------------------------------------------------------------------------
CREATE TABLE suppliers (
    supplier_id INT AUTO_INCREMENT PRIMARY KEY,
    supplier_name VARCHAR(150) NOT NULL,
    phone VARCHAR(30) NOT NULL,
    email VARCHAR(120),
    address TEXT
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 4. customers
-- ----------------------------------------------------------------------------
CREATE TABLE customers (
    customer_id INT AUTO_INCREMENT PRIMARY KEY,
    customer_name VARCHAR(150) NOT NULL,
    phone VARCHAR(30),
    address TEXT
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 5. products
-- ----------------------------------------------------------------------------
CREATE TABLE products (
    product_id INT AUTO_INCREMENT PRIMARY KEY,
    barcode VARCHAR(50) NOT NULL UNIQUE,
    product_name VARCHAR(150) NOT NULL,
    category_id INT NOT NULL,
    supplier_id INT NOT NULL,
    cost_price DECIMAL(10, 2) NOT NULL,
    selling_price DECIMAL(10, 2) NOT NULL,
    stock_qty INT NOT NULL DEFAULT 0,
    image VARCHAR(255) DEFAULT '',
    CONSTRAINT chk_products_cost CHECK (cost_price >= 0),
    CONSTRAINT chk_products_selling CHECK (selling_price >= 0),
    CONSTRAINT chk_products_stock CHECK (stock_qty >= 0),
    CONSTRAINT fk_products_category FOREIGN KEY (category_id)
        REFERENCES categories(category_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_products_supplier FOREIGN KEY (supplier_id)
        REFERENCES suppliers(supplier_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    INDEX idx_products_name (product_name),
    INDEX idx_products_category (category_id),
    INDEX idx_products_supplier (supplier_id)
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 6. sales
-- ----------------------------------------------------------------------------
CREATE TABLE sales (
    sale_id INT AUTO_INCREMENT PRIMARY KEY,
    invoice_no VARCHAR(30) NOT NULL UNIQUE,
    customer_id INT NOT NULL,
    user_id INT NOT NULL,
    sale_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    subtotal DECIMAL(10, 2) NOT NULL,
    discount DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    total DECIMAL(10, 2) NOT NULL,
    paid_amount DECIMAL(10, 2) NOT NULL,
    CONSTRAINT chk_sales_subtotal CHECK (subtotal >= 0),
    CONSTRAINT chk_sales_discount CHECK (discount >= 0),
    CONSTRAINT chk_sales_total CHECK (total >= 0),
    CONSTRAINT chk_sales_paid CHECK (paid_amount >= 0),
    CONSTRAINT fk_sales_customer FOREIGN KEY (customer_id)
        REFERENCES customers(customer_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_sales_user FOREIGN KEY (user_id)
        REFERENCES users(user_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    INDEX idx_sales_date (sale_date),
    INDEX idx_sales_customer (customer_id)
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 7. sale_details
-- ----------------------------------------------------------------------------
CREATE TABLE sale_details (
    detail_id INT AUTO_INCREMENT PRIMARY KEY,
    sale_id INT NOT NULL,
    product_id INT NOT NULL,
    quantity INT NOT NULL,
    unit_price DECIMAL(10, 2) NOT NULL,
    unit_cost DECIMAL(10, 2) NOT NULL,
    line_total DECIMAL(10, 2) NOT NULL,
    CONSTRAINT chk_details_qty CHECK (quantity > 0),
    CONSTRAINT chk_details_price CHECK (unit_price >= 0),
    CONSTRAINT chk_details_cost CHECK (unit_cost >= 0),
    CONSTRAINT chk_details_total CHECK (line_total >= 0),
    CONSTRAINT fk_details_sale FOREIGN KEY (sale_id)
        REFERENCES sales(sale_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_details_product FOREIGN KEY (product_id)
        REFERENCES products(product_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    INDEX idx_details_sale (sale_id),
    INDEX idx_details_product (product_id)
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 8. stock_transactions
-- ----------------------------------------------------------------------------
CREATE TABLE stock_transactions (
    stock_id INT AUTO_INCREMENT PRIMARY KEY,
    product_id INT NOT NULL,
    user_id INT NOT NULL,
    transaction_type ENUM('IN', 'OUT') NOT NULL,
    quantity INT NOT NULL,
    transaction_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reference VARCHAR(150) DEFAULT '',
    CONSTRAINT chk_stock_qty CHECK (quantity > 0),
    CONSTRAINT fk_stock_product FOREIGN KEY (product_id)
        REFERENCES products(product_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_stock_user FOREIGN KEY (user_id)
        REFERENCES users(user_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    INDEX idx_stock_product (product_id),
    INDEX idx_stock_date (transaction_date)
) ENGINE=InnoDB;

-- ============================================================================
-- SEED DATA
-- Demo accounts (bcrypt hashed):
--   admin   / admin123   (Admin)
--   cashier / cashier123 (Cashier)
-- ============================================================================

INSERT INTO users (username, password_hash, full_name, role, is_active) VALUES
('admin',   '$2b$12$/SYL3FNjhMcxFPWg2nU.8uqMfkbzuhPPTkzaogLERhAtLXDhn8jAC', 'Sokha Admin',  'Admin',   1),
('cashier', '$2b$12$q4pj5P4AfsVLN7lhv9XFlemUU9/MPy8HKWaVeVqqEAQ9fcHWuA4hW', 'Dara Cashier', 'Cashier', 1);

-- 5 Categories (matching UI design reference)
INSERT INTO categories (category_name, description) VALUES
('Groceries',     'Daily pantry staples, dairy, bread, rice, cooking oils and fresh essentials'),
('Beverages',     'Drinking water, coffee, tea, juices, energy drinks and soft drinks'),
('Snacks',        'Chips, biscuits, chocolates, nuts and ready-to-eat light snacks'),
('Personal Care', 'Soaps, shampoos, toothpaste, skincare and hygiene products'),
('Household',     'Cleaning detergents, tissues, kitchen supplies and home essentials');

-- 5 Suppliers
INSERT INTO suppliers (supplier_name, phone, email, address) VALUES
('Mekong Fresh Distributors',  '+855 23 881 101', 'orders@mekongfresh.com',    'No. 45 Monivong Blvd, Phnom Penh'),
('Apex Beverage Supply Co.',   '+855 23 882 204', 'sales@apexbeverage.com',    'No. 112 Russian Blvd, Phnom Penh'),
('Golden Grain & Snack Ltd.',  '+855 23 883 309', 'contact@goldengrain.com',   'No. 88 Mao Tse Toung Blvd, Phnom Penh'),
('PureLife Care Wholesale',    '+855 23 884 415', 'supply@purelifecare.com',   'No. 27 Street 271, Phnom Penh'),
('HomeBright Trading Co.',     '+855 23 885 522', 'info@homebright.com',       'No. 64 National Road 1, Phnom Penh');

-- 11 Customers (Walk-in Customer + 10 registered customers)
INSERT INTO customers (customer_name, phone, address) VALUES
('Walk-in Customer', 'N/A',             'Counter Retail'),
('John Carter',      '+855 12 340 101', 'Street 63, BKK1, Phnom Penh'),
('Mary Lopez',       '+855 12 340 102', 'Street 310, Chamkarmon, Phnom Penh'),
('James Wilson',     '+855 12 340 103', 'Toul Kork, Phnom Penh'),
('Emily Davis',      '+855 12 340 104', 'Sen Sok, Phnom Penh'),
('Robert Miller',    '+855 12 340 105', 'Daun Penh, Phnom Penh'),
('Sophia Chen',      '+855 12 340 106', 'Chroy Changvar, Phnom Penh'),
('Vannak Sok',       '+855 12 340 107', 'Meanchey, Phnom Penh'),
('Sreymom Keo',      '+855 12 340 108', 'Russey Keo, Phnom Penh'),
('David Kim',        '+855 12 340 109', 'BKK3, Phnom Penh'),
('Nary Pich',        '+855 12 340 110', '7 Makara, Phnom Penh');

-- 35 Products across 5 categories (includes exam checkout example items: Milk, Coffee, Bread, Water)
INSERT INTO products (barcode, product_name, category_id, supplier_id, cost_price, selling_price, stock_qty, image) VALUES
-- Groceries (8 items)
('8850001001', 'Milk',                     1, 1, 1.00, 1.50, 48, 'resources/images/products/8850001001.png'),
('8850001002', 'Bread',                    1, 1, 0.80, 1.25, 36, 'resources/images/products/8850001002.png'),
('8850001003', 'Jasmine Rice 5kg',         1, 1, 4.80, 6.50, 24, 'resources/images/products/8850001003.png'),
('8850001004', 'Farm Fresh Eggs (10pc)',   1, 1, 1.50, 2.20, 30, 'resources/images/products/8850001004.png'),
('8850001005', 'Vegetable Cooking Oil 1L', 1, 1, 1.85, 2.60, 19, 'resources/images/products/8850001005.png'),
('8850001006', 'Instant Noodles Pack',     1, 3, 0.30, 0.55, 85, 'resources/images/products/8850001006.png'),
('8850001007', 'Canned Sardines Tomato',   1, 1, 0.75, 1.20,  7, 'resources/images/products/8850001007.png'),
('8850001008', 'Refined White Sugar 1kg',  1, 1, 0.90, 1.40, 28, 'resources/images/products/8850001008.png'),

-- Beverages (8 items)
('8850002001', 'Coffee',                   2, 2, 1.60, 2.50, 42, 'resources/images/products/8850002001.png'),
('8850002002', 'Water',                    2, 2, 0.25, 0.50, 120, 'resources/images/products/8850002002.png'),
('8850002003', 'Iced Green Tea 500ml',     2, 2, 0.55, 0.95, 54, 'resources/images/products/8850002003.png'),
('8850002004', 'Orange Juice 1L',          2, 2, 1.45, 2.25, 22, 'resources/images/products/8850002004.png'),
('8850002005', 'Sparkling Cola 330ml',     2, 2, 0.40, 0.75, 65, 'resources/images/products/8850002005.png'),
('8850002006', 'Energy Drink Can 250ml',   2, 2, 0.65, 1.10,  6, 'resources/images/products/8850002006.png'),
('8850002007', 'Soy Milk Original 250ml',  2, 2, 0.45, 0.80, 38, 'resources/images/products/8850002007.png'),
('8850002008', 'Lemon Iced Tea 500ml',     2, 2, 0.50, 0.90, 40, 'resources/images/products/8850002008.png'),

-- Snacks (7 items)
('8850003001', 'Sea Salt Potato Chips',    3, 3, 0.95, 1.50, 34, 'resources/images/products/8850003001.png'),
('8850003002', 'Dark Chocolate Bar 90g',   3, 3, 1.20, 2.00, 26, 'resources/images/products/8850003002.png'),
('8850003003', 'Butter Cookies Tin',       3, 3, 2.10, 3.40, 15, 'resources/images/products/8850003003.png'),
('8850003004', 'Roasted Peanuts 150g',     3, 3, 0.85, 1.45,  8, 'resources/images/products/8850003004.png'),
('8850003005', 'Cheese Crackers Pack',     3, 3, 0.70, 1.20, 41, 'resources/images/products/8850003005.png'),
('8850003006', 'Crispy Seaweed Snack',     3, 3, 0.60, 1.00, 45, 'resources/images/products/8850003006.png'),
('8850003007', 'Strawberry Wafer Rolls',   3, 3, 0.80, 1.35,  5, 'resources/images/products/8850003007.png'),

-- Personal Care (6 items)
('8850004001', 'Herbal Shampoo 400ml',     4, 4, 2.80, 4.50, 20, 'resources/images/products/8850004001.png'),
('8850004002', 'Mint Toothpaste 150g',     4, 4, 1.15, 1.90, 32, 'resources/images/products/8850004002.png'),
('8850004003', 'Moisturizing Body Wash',   4, 4, 2.60, 4.20, 18, 'resources/images/products/8850004003.png'),
('8850004004', 'Antibacterial Hand Soap',  4, 4, 1.10, 1.85,  9, 'resources/images/products/8850004004.png'),
('8850004005', 'Soft Bristle Toothbrush',  4, 4, 0.65, 1.25, 29, 'resources/images/products/8850004005.png'),
('8850004006', 'Alcohol Hand Sanitizer',   4, 4, 1.20, 2.10, 25, 'resources/images/products/8850004006.png'),

-- Household (6 items)
('8850005001', 'Dishwashing Liquid 750ml', 5, 5, 1.40, 2.30, 27, 'resources/images/products/8850005001.png'),
('8850005002', 'Laundry Detergent 2kg',    5, 5, 3.60, 5.50, 16, 'resources/images/products/8850005002.png'),
('8850005003', 'Facial Tissue Box (3pk)',  5, 5, 1.70, 2.75, 23, 'resources/images/products/8850005003.png'),
('8850005004', 'Kitchen Paper Towels',     5, 5, 1.30, 2.20,  4, 'resources/images/products/8850005004.png'),
('8850005005', 'Heavy-Duty Trash Bags',    5, 5, 1.25, 2.10, 31, 'resources/images/products/8850005005.png'),
('8850005006', 'Multi-Surface Floor Clean',5, 5, 2.00, 3.25, 14, 'resources/images/products/8850005006.png');

-- Initial stock-in records for auditability
INSERT INTO stock_transactions (product_id, user_id, transaction_type, quantity, transaction_date, reference)
SELECT product_id, 1, 'IN', stock_qty + 10, DATE_SUB(NOW(), INTERVAL 15 DAY), 'INITIAL-STOCK-LOAD'
FROM products;

-- Sample historical sales across the last 7 days (including today) so charts & reports populate live
INSERT INTO sales (invoice_no, customer_id, user_id, sale_date, subtotal, discount, total, paid_amount) VALUES
('INV-SEED-0001', 2, 1, DATE_SUB(NOW(), INTERVAL 6 DAY), 26.50, 1.50, 25.00, 30.00),
('INV-SEED-0002', 3, 2, DATE_SUB(NOW(), INTERVAL 5 DAY), 18.75, 0.00, 18.75, 20.00),
('INV-SEED-0003', 4, 2, DATE_SUB(NOW(), INTERVAL 4 DAY), 32.40, 2.40, 30.00, 30.00),
('INV-SEED-0004', 5, 1, DATE_SUB(NOW(), INTERVAL 3 DAY), 22.90, 0.90, 22.00, 25.00),
('INV-SEED-0005', 6, 2, DATE_SUB(NOW(), INTERVAL 2 DAY), 41.20, 1.20, 40.00, 50.00),
('INV-SEED-0006', 7, 1, DATE_SUB(NOW(), INTERVAL 1 DAY), 54.00, 4.00, 50.00, 50.00),
('INV-SEED-0007', 2, 2, DATE_SUB(NOW(), INTERVAL 4 HOUR), 15.00, 1.00, 14.00, 20.00),
('INV-SEED-0008', 3, 1, DATE_SUB(NOW(), INTERVAL 2 HOUR), 29.85, 0.85, 29.00, 30.00),
('INV-SEED-0009', 1, 2, DATE_SUB(NOW(), INTERVAL 30 MINUTE), 19.65, 0.00, 19.65, 20.00);

-- Matching sale_details (with unit_cost snapshots for profit reports)
INSERT INTO sale_details (sale_id, product_id, quantity, unit_price, unit_cost, line_total) VALUES
-- Sale 1 ($26.50)
(1,  3, 2, 6.50, 4.80, 13.00),
(1,  9, 3, 2.50, 1.60,  7.50),
(1, 17, 4, 1.50, 0.95,  6.00),
-- Sale 2 ($18.75)
(2,  1, 4, 1.50, 1.00,  6.00),
(2,  2, 3, 1.25, 0.80,  3.75),
(2, 24, 2, 4.50, 2.80,  9.00),
-- Sale 3 ($32.40)
(3, 31, 3, 5.50, 3.60, 16.50),
(3, 26, 2, 4.20, 2.60,  8.40),
(3,  9, 3, 2.50, 1.60,  7.50),
-- Sale 4 ($22.90)
(4,  4, 4, 2.20, 1.50,  8.80),
(4, 12, 3, 2.25, 1.45,  6.75),
(4, 20, 3, 1.45, 0.85,  4.35),
(4, 10, 6, 0.50, 0.25,  3.00),
-- Sale 5 ($41.20)
(5,  3, 3, 6.50, 4.80, 19.50),
(5, 19, 3, 3.40, 2.10, 10.20),
(5, 30, 5, 2.30, 1.40, 11.50),
-- Sale 6 ($54.00)
(6, 24, 4, 4.50, 2.80, 18.00),
(6, 31, 4, 5.50, 3.60, 22.00),
(6, 18, 7, 2.00, 1.20, 14.00),
-- Sale 7 ($15.00 - exact exam checkout example!)
(7,  1, 2, 1.50, 1.00,  3.00),
(7,  9, 3, 2.50, 1.60,  7.50),
(7,  2, 2, 1.25, 0.80,  2.50),
(7, 10, 4, 0.50, 0.25,  2.00),
-- Sale 8 ($29.85)
(8,  5, 4, 2.60, 1.85, 10.40),
(8, 32, 3, 2.75, 1.70,  8.25),
(8, 25, 4, 1.90, 1.15,  7.60),
(8, 21, 3, 1.20, 0.70,  3.60),
-- Sale 9 ($19.65)
(9,  9, 3, 2.50, 1.60,  7.50),
(9, 11, 5, 0.95, 0.55,  4.75),
(9, 17, 3, 1.50, 0.95,  4.50),
(9, 20, 2, 1.45, 0.85,  2.90);

-- Matching OUT stock_transactions for seeded sales
INSERT INTO stock_transactions (product_id, user_id, transaction_type, quantity, transaction_date, reference)
SELECT sd.product_id, s.user_id, 'OUT', sd.quantity, s.sale_date, s.invoice_no
FROM sale_details sd
JOIN sales s ON s.sale_id = sd.sale_id;
