-- ORIMS schema (MySQL 8). Based on the e-commerce ERD + inventory extension.
-- Runs automatically the first time the db container starts.
SET NAMES utf8mb4;
-- ========== MASTER DATA ==========
CREATE TABLE geography (
  zip INT PRIMARY KEY,
  city VARCHAR(100),
  region VARCHAR(50),
  district VARCHAR(50)
) ENGINE = InnoDB;
CREATE TABLE products (
  product_id INT PRIMARY KEY AUTO_INCREMENT,
  product_name VARCHAR(200) NOT NULL,
  category VARCHAR(50),
  segment VARCHAR(50),
  size VARCHAR(5),
  color VARCHAR(30),
  price DECIMAL(12, 2) NOT NULL,
  cogs DECIMAL(12, 2) NOT NULL,
  CONSTRAINT ck_prod_margin CHECK (cogs < price),
  CONSTRAINT ck_prod_size CHECK (
    size IS NULL
    OR size IN ('S', 'M', 'L', 'XL')
  ),
  INDEX idx_prod_category (category)
) ENGINE = InnoDB;
CREATE TABLE customers (
  customer_id INT PRIMARY KEY AUTO_INCREMENT,
  zip INT NOT NULL,
  signup_date DATE,
  gender VARCHAR(20),
  age_group VARCHAR(20),
  acquisition_channel VARCHAR(50),
  FOREIGN KEY (zip) REFERENCES geography(zip)
) ENGINE = InnoDB;
CREATE TABLE promotions (
  promo_id VARCHAR(20) PRIMARY KEY,
  -- e.g. PROMO-0001
  promo_name VARCHAR(100),
  promo_type VARCHAR(20),
  discount_value DECIMAL(10, 2),
  start_date DATE,
  end_date DATE,
  applicable_category VARCHAR(50) NULL,
  -- NULL = all categories
  CONSTRAINT ck_promo_dates CHECK (start_date <= end_date)
) ENGINE = InnoDB;
-- ========== TRANSACTIONS ==========
CREATE TABLE orders (
  order_id INT PRIMARY KEY AUTO_INCREMENT,
  order_date DATE NOT NULL,
  customer_id INT NOT NULL,
  zip INT NOT NULL,
  -- delivery postal code
  order_status VARCHAR(20) NOT NULL,
  -- created/shipped/delivered/cancelled/returned
  payment_method VARCHAR(30),
  device_type VARCHAR(30),
  order_source VARCHAR(30),
  FOREIGN KEY (customer_id) REFERENCES customers(customer_id),
  FOREIGN KEY (zip) REFERENCES geography(zip),
  INDEX idx_orders_date (order_date),
  INDEX idx_orders_status (order_status)
) ENGINE = InnoDB;
CREATE TABLE order_items (
  order_item_id BIGINT PRIMARY KEY AUTO_INCREMENT,
  -- the data repeats a product on several lines of one order
  order_id INT NOT NULL,
  product_id INT NOT NULL,
  quantity INT NOT NULL,
  unit_price DECIMAL(12, 2) NOT NULL,
  -- after promotion
  discount_amount DECIMAL(12, 2) DEFAULT 0,
  promo_id VARCHAR(20) NULL,
  promo_id_2 VARCHAR(20) NULL,
  CONSTRAINT ck_item_qty CHECK (quantity > 0),
  FOREIGN KEY (order_id) REFERENCES orders(order_id),
  FOREIGN KEY (product_id) REFERENCES products(product_id),
  FOREIGN KEY (promo_id) REFERENCES promotions(promo_id),
  FOREIGN KEY (promo_id_2) REFERENCES promotions(promo_id)
) ENGINE = InnoDB;
CREATE TABLE payments (
  order_id INT PRIMARY KEY,
  -- 1:1 with orders (shared PK)
  payment_method VARCHAR(30),
  payment_value DECIMAL(12, 2),
  installments INT,
  FOREIGN KEY (order_id) REFERENCES orders(order_id)
) ENGINE = InnoDB;
CREATE TABLE shipments (
  order_id INT PRIMARY KEY,
  ship_date DATE,
  delivery_date DATE NULL,
  shipping_fee DECIMAL(10, 2),
  FOREIGN KEY (order_id) REFERENCES orders(order_id)
) ENGINE = InnoDB;
CREATE TABLE returns (
  return_id VARCHAR(20) PRIMARY KEY,
  -- e.g. RET-000001
  order_id INT NOT NULL,
  product_id INT NOT NULL,
  return_date DATE,
  return_reason VARCHAR(100),
  return_quantity INT,
  refund_amount DECIMAL(12, 2),
  FOREIGN KEY (order_id) REFERENCES orders(order_id),
  FOREIGN KEY (product_id) REFERENCES products(product_id)
) ENGINE = InnoDB;
CREATE TABLE reviews (
  review_id VARCHAR(20) PRIMARY KEY,
  -- e.g. REV-0000001
  order_id INT NOT NULL,
  product_id INT NOT NULL,
  customer_id INT NOT NULL,
  review_date DATE,
  rating INT,
  review_title VARCHAR(200),
  CONSTRAINT ck_rating CHECK (
    rating BETWEEN 1 AND 5
  ),
  FOREIGN KEY (order_id) REFERENCES orders(order_id),
  FOREIGN KEY (product_id) REFERENCES products(product_id),
  FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
) ENGINE = InnoDB;
CREATE TABLE sales (
  -- daily aggregate, no FKs (per ERD)
  sale_date DATE PRIMARY KEY,
  revenue DECIMAL(14, 2),
  cogs DECIMAL(14, 2)
) ENGINE = InnoDB;
-- ========== ORIMS INVENTORY EXTENSION ==========
CREATE TABLE suppliers (
  supplier_id INT PRIMARY KEY AUTO_INCREMENT,
  supplier_name VARCHAR(100) NOT NULL,
  lead_time_days INT NOT NULL DEFAULT 7,
  email VARCHAR(120)
) ENGINE = InnoDB;
CREATE TABLE product_stock (
  -- current stock, one row per product
  product_id INT PRIMARY KEY,
  on_hand INT NOT NULL DEFAULT 0,
  reserved INT NOT NULL DEFAULT 0,
  reorder_point INT NOT NULL DEFAULT 20,
  reorder_qty INT NOT NULL DEFAULT 100,
  supplier_id INT NULL,
  CONSTRAINT ck_stock_nonneg CHECK (
    on_hand >= 0
    AND reserved >= 0
  ),
  CONSTRAINT ck_stock_reserved CHECK (reserved <= on_hand),
  FOREIGN KEY (product_id) REFERENCES products(product_id),
  FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id)
) ENGINE = InnoDB;
CREATE TABLE inventory_movements (
  -- append-only ledger = audit trail of stock
  movement_id BIGINT PRIMARY KEY AUTO_INCREMENT,
  product_id INT NOT NULL,
  movement_type ENUM(
    'receipt',
    'reserve',
    'release',
    'sale',
    'return',
    'adjustment'
  ) NOT NULL,
  qty_change INT NOT NULL,
  ref_type VARCHAR(20),
  -- 'order', 'po', 'manual'
  ref_id INT,
  created_by INT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (product_id) REFERENCES products(product_id),
  INDEX idx_mov_product (product_id, created_at)
) ENGINE = InnoDB;
CREATE TABLE purchase_orders (
  po_id INT PRIMARY KEY AUTO_INCREMENT,
  supplier_id INT NOT NULL,
  status ENUM('draft', 'ordered', 'received', 'cancelled') NOT NULL DEFAULT 'draft',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  expected_date DATE NULL,
  received_at DATETIME NULL,
  FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id)
) ENGINE = InnoDB;
CREATE TABLE purchase_order_items (
  po_id INT NOT NULL,
  product_id INT NOT NULL,
  qty_ordered INT NOT NULL,
  qty_received INT NOT NULL DEFAULT 0,
  unit_cost DECIMAL(12, 2) NOT NULL,
  PRIMARY KEY (po_id, product_id),
  CONSTRAINT ck_poi_qty CHECK (qty_ordered > 0),
  FOREIGN KEY (po_id) REFERENCES purchase_orders(po_id),
  FOREIGN KEY (product_id) REFERENCES products(product_id)
) ENGINE = InnoDB;
-- ========== SECURITY / AUDIT ==========
CREATE TABLE users (
  user_id INT PRIMARY KEY AUTO_INCREMENT,
  username VARCHAR(50) NOT NULL UNIQUE,
  password_hash VARCHAR(100) NOT NULL,
  role ENUM('admin', 'manager', 'staff') NOT NULL DEFAULT 'staff',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE = InnoDB;
CREATE TABLE audit_log (
  audit_id BIGINT PRIMARY KEY AUTO_INCREMENT,
  user_id INT NULL,
  action VARCHAR(50) NOT NULL,
  table_name VARCHAR(50) NOT NULL,
  record_id VARCHAR(50),
  old_value JSON NULL,
  new_value JSON NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE = InnoDB;