-- GamingStore: E-Commerce Order Processing System (MySQL 8.0.16+)
DROP DATABASE IF EXISTS gaming_store;
CREATE DATABASE gaming_store CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE gaming_store;

CREATE TABLE users (
  user_id INT AUTO_INCREMENT PRIMARY KEY,
  full_name VARCHAR(100) NOT NULL,
  email VARCHAR(120) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  phone VARCHAR(20),
  address VARCHAR(255),
  role ENUM('admin','customer') NOT NULL DEFAULT 'customer',
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT chk_users_email CHECK (email LIKE '%_@_%._%')
) ENGINE=InnoDB;

CREATE TABLE categories (
  category_id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(60) NOT NULL UNIQUE
) ENGINE=InnoDB;

CREATE TABLE suppliers (
  supplier_id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(100) NOT NULL UNIQUE,
  email VARCHAR(120),
  phone VARCHAR(20)
) ENGINE=InnoDB;

CREATE TABLE products (
  product_id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(150) NOT NULL,
  description TEXT,
  category_id INT NOT NULL,
  supplier_id INT NOT NULL,
  price DECIMAL(10,2) NOT NULL,
  stock_qty INT NOT NULL DEFAULT 0,
  reorder_level INT NOT NULL DEFAULT 5,
  reorder_qty INT NOT NULL DEFAULT 20,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  CONSTRAINT chk_price CHECK (price > 0),
  CONSTRAINT chk_stock CHECK (stock_qty >= 0),
  CONSTRAINT chk_reorder CHECK (reorder_level >= 0 AND reorder_qty > 0),
  CONSTRAINT fk_prod_cat FOREIGN KEY (category_id) REFERENCES categories(category_id),
  CONSTRAINT fk_prod_sup FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id),
  INDEX idx_prod_name (name)
) ENGINE=InnoDB;

CREATE TABLE supplier_orders (
  so_id INT AUTO_INCREMENT PRIMARY KEY,
  supplier_id INT NOT NULL,
  created_by INT NOT NULL,
  status ENUM('pending','received','cancelled') NOT NULL DEFAULT 'pending',
  ordered_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  received_at DATETIME NULL,
  CONSTRAINT fk_so_sup FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id),
  CONSTRAINT fk_so_admin FOREIGN KEY (created_by) REFERENCES users(user_id)
) ENGINE=InnoDB;

CREATE TABLE supplier_order_items (
  so_id INT NOT NULL,
  product_id INT NOT NULL,
  quantity INT NOT NULL,
  unit_cost DECIMAL(10,2) NOT NULL,
  PRIMARY KEY (so_id, product_id),
  CONSTRAINT chk_soi CHECK (quantity > 0 AND unit_cost >= 0),
  CONSTRAINT fk_soi_so FOREIGN KEY (so_id) REFERENCES supplier_orders(so_id) ON DELETE CASCADE,
  CONSTRAINT fk_soi_prod FOREIGN KEY (product_id) REFERENCES products(product_id)
) ENGINE=InnoDB;

CREATE TABLE promo_codes (
  promo_id INT AUTO_INCREMENT PRIMARY KEY,
  code VARCHAR(30) NOT NULL UNIQUE,
  discount_pct TINYINT NOT NULL,
  valid_from DATE NOT NULL,
  valid_to DATE NOT NULL,
  max_uses INT NULL,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  CONSTRAINT chk_promo CHECK (discount_pct BETWEEN 1 AND 90 AND valid_to >= valid_from AND (max_uses IS NULL OR max_uses > 0))
) ENGINE=InnoDB;

CREATE TABLE cart_items (
  user_id INT NOT NULL,
  product_id INT NOT NULL,
  quantity INT NOT NULL,
  PRIMARY KEY (user_id, product_id),
  CONSTRAINT chk_cart_qty CHECK (quantity > 0),
  CONSTRAINT fk_cart_user FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
  CONSTRAINT fk_cart_prod FOREIGN KEY (product_id) REFERENCES products(product_id)
) ENGINE=InnoDB;

-- subtotal/discount/total are intentional historical snapshots (prices and promos change later)
CREATE TABLE orders (
  order_id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  promo_id INT NULL,
  order_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  payment_method ENUM('card','wallet','cash_on_delivery') NOT NULL,
  shipping_address VARCHAR(255) NOT NULL,
  subtotal DECIMAL(12,2) NOT NULL DEFAULT 0,
  discount_amount DECIMAL(12,2) NOT NULL DEFAULT 0,
  total DECIMAL(12,2) NOT NULL DEFAULT 0,
  status ENUM('paid','cancelled') NOT NULL DEFAULT 'paid',
  CONSTRAINT chk_order_amounts CHECK (subtotal >= 0 AND discount_amount >= 0 AND discount_amount <= subtotal AND total >= 0),
  CONSTRAINT fk_ord_user FOREIGN KEY (user_id) REFERENCES users(user_id),
  CONSTRAINT fk_ord_promo FOREIGN KEY (promo_id) REFERENCES promo_codes(promo_id)
) ENGINE=InnoDB;

CREATE TABLE order_items (
  order_id INT NOT NULL,
  product_id INT NOT NULL,
  quantity INT NOT NULL,
  unit_price DECIMAL(10,2) NOT NULL DEFAULT 0,   -- set by trigger from products.price
  PRIMARY KEY (order_id, product_id),
  CONSTRAINT chk_oi CHECK (quantity > 0 AND unit_price >= 0),
  CONSTRAINT fk_oi_ord FOREIGN KEY (order_id) REFERENCES orders(order_id) ON DELETE CASCADE,
  CONSTRAINT fk_oi_prod FOREIGN KEY (product_id) REFERENCES products(product_id)
) ENGINE=InnoDB;

-- ===================== TRIGGERS =====================
DELIMITER $$

-- Promo must be active, in date range, and under its usage limit
CREATE TRIGGER trg_orders_promo_check BEFORE INSERT ON orders FOR EACH ROW
BEGIN
  DECLARE v_valid INT DEFAULT 0;
  DECLARE v_max INT;
  DECLARE v_used INT;
  IF NEW.promo_id IS NOT NULL THEN
    SELECT COUNT(*), MAX(max_uses) INTO v_valid, v_max FROM promo_codes
     WHERE promo_id = NEW.promo_id AND is_active AND CURDATE() BETWEEN valid_from AND valid_to;
    IF v_valid = 0 THEN
      SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Promo code is invalid or expired';
    END IF;
    SELECT COUNT(*) INTO v_used FROM orders WHERE promo_id = NEW.promo_id AND status <> 'cancelled';
    IF v_max IS NOT NULL AND v_used >= v_max THEN
      SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Promo code usage limit reached';
    END IF;
  END IF;
END$$

-- Lock the product row, verify stock, and snapshot the current price
CREATE TRIGGER trg_oi_before_insert BEFORE INSERT ON order_items FOR EACH ROW
BEGIN
  DECLARE v_stock INT;
  DECLARE v_price DECIMAL(10,2);
  DECLARE v_active BOOLEAN;
  SELECT stock_qty, price, is_active INTO v_stock, v_price, v_active
    FROM products WHERE product_id = NEW.product_id FOR UPDATE;
  IF NOT v_active THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'A product in your cart is no longer sold';
  END IF;
  IF v_stock < NEW.quantity THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Insufficient stock for one of the products';
  END IF;
  SET NEW.unit_price = v_price;
END$$

CREATE TRIGGER trg_oi_after_insert AFTER INSERT ON order_items FOR EACH ROW
BEGIN
  UPDATE products SET stock_qty = stock_qty - NEW.quantity WHERE product_id = NEW.product_id;
END$$

-- Supplier order status can only move from 'pending'; stamp the receive time
CREATE TRIGGER trg_so_before_update BEFORE UPDATE ON supplier_orders FOR EACH ROW
BEGIN
  IF OLD.status <> 'pending' AND NEW.status <> OLD.status THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Only pending supplier orders can change status';
  END IF;
  IF NEW.status = 'received' AND OLD.status = 'pending' THEN
    SET NEW.received_at = NOW();
  END IF;
END$$

-- Confirming arrival adds the ordered quantities to stock
CREATE TRIGGER trg_so_after_update AFTER UPDATE ON supplier_orders FOR EACH ROW
BEGIN
  IF OLD.status = 'pending' AND NEW.status = 'received' THEN
    UPDATE products p JOIN supplier_order_items i ON i.product_id = p.product_id
       SET p.stock_qty = p.stock_qty + i.quantity
     WHERE i.so_id = NEW.so_id;
  END IF;
END$$

-- A cancelled order can never be reopened
CREATE TRIGGER trg_orders_before_update BEFORE UPDATE ON orders FOR EACH ROW
BEGIN
  IF OLD.status = 'cancelled' AND NEW.status <> 'cancelled' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'A cancelled order cannot be reopened';
  END IF;
END$$

-- Cancelling a paid order puts its items back in stock
CREATE TRIGGER trg_orders_after_update AFTER UPDATE ON orders FOR EACH ROW
BEGIN
  IF OLD.status = 'paid' AND NEW.status = 'cancelled' THEN
    UPDATE products p JOIN order_items oi ON oi.product_id = p.product_id
       SET p.stock_qty = p.stock_qty + oi.quantity
     WHERE oi.order_id = NEW.order_id;
  END IF;
END$$

DELIMITER ;
