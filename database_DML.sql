-- GamingStore sample data. Logins: admin@gamingstore.com / admin123 ; customers (sara@example.com, omar@example.com, nour@example.com) / cust123
USE gaming_store;

INSERT INTO users (full_name,email,password_hash,phone,address,role) VALUES
('Store Admin','admin@gamingstore.com','pbkdf2:sha256:1000000$TEuI6eDPWryD1BTC$524304d0faa661df5f30dfe68fae0e905ef6f0525da634be1db96a6e1824f409','01000000001','HQ, Alexandria','admin'),
('Sara Ahmed','sara@example.com','pbkdf2:sha256:1000000$CVbFiZlA9Tjq0icR$041aaf9f06daa90904e62a9921830a6ef1df499699a039c09ac17ba59bacb068','01000000002','12 Corniche St, Alexandria','customer'),
('Omar Khaled','omar@example.com','pbkdf2:sha256:1000000$CVbFiZlA9Tjq0icR$041aaf9f06daa90904e62a9921830a6ef1df499699a039c09ac17ba59bacb068','01000000003','45 Smouha, Alexandria','customer'),
('Nour Hassan','nour@example.com','pbkdf2:sha256:1000000$CVbFiZlA9Tjq0icR$041aaf9f06daa90904e62a9921830a6ef1df499699a039c09ac17ba59bacb068','01000000004','8 Stanley, Alexandria','customer');

INSERT INTO categories (name) VALUES ('Keyboards & Mice'),('Headsets'),('Controllers'),('Monitors'),('Accessories');
INSERT INTO suppliers (name,email,phone) VALUES
('KeyForge Distribution','sales@keyforge.example','0300000001'),
('SoundWave Imports','orders@soundwave.example','0300000002'),
('PixelPro Wholesale','b2b@pixelpro.example','0300000003');

INSERT INTO products (name,description,category_id,supplier_id,price,stock_qty,reorder_level,reorder_qty) VALUES
('K70 Mechanical Keyboard','Hot-swappable switches, RGB, aluminium frame',1,1,89.99,40,10,30),
('Wireless Keyboard 75%','Bluetooth + 2.4GHz compact board',1,1,119.00,25,8,20),
('M5 Pro Gaming Mouse','26K DPI optical sensor, 6 buttons',1,1,59.99,60,15,40),
('Ultralight Mouse X','58g honeycomb wireless mouse',1,1,79.50,4,5,25),
('7.1 Surround Headset','USB headset with detachable mic',2,2,129.00,30,8,20),
('Air Wireless Headset','Low-latency wireless, 30h battery',2,2,149.99,18,6,20),
('Studio Earbuds G','In-ear gaming earbuds with mic',2,2,49.00,3,8,30),
('Pro Controller','Wireless controller, hall-effect sticks',3,3,69.99,45,10,30),
('Elite Controller V2','Back paddles, swappable thumbsticks',3,3,179.00,12,5,15),
('27" 165Hz Monitor','QHD IPS, 1ms response',4,3,299.00,15,4,10),
('34" Ultrawide Curved','WQHD 144Hz curved VA panel',4,3,499.00,8,3,6),
('XXL Mouse Pad','900x400mm stitched edges',5,1,19.99,100,20,60),
('RGB LED Strip Kit','2m strip with remote',5,2,24.99,70,15,40),
('Webcam 1080p','Autofocus webcam with privacy shutter',5,2,54.00,0,5,25);

INSERT INTO promo_codes (code,discount_pct,valid_from,valid_to,max_uses,is_active) VALUES
('SAVE10',10,'2026-01-01','2027-12-31',100,TRUE),
('WELCOME15',15,'2026-01-01','2027-12-31',50,TRUE),
('EXPIRED20',20,'2025-01-01','2025-12-31',NULL,TRUE),
('FLASH25',25,'2026-01-01','2027-12-31',1000,FALSE);

INSERT INTO orders (user_id,promo_id,order_date,payment_method,shipping_address) VALUES
(2,NULL,'2026-10-05 14:20:00','card','12 Corniche St, Alexandria'),
(2,1,'2026-11-02 19:05:00','wallet','12 Corniche St, Alexandria'),
(3,NULL,'2026-11-15 11:40:00','cash_on_delivery','45 Smouha, Alexandria'),
(3,2,'2026-12-01 16:30:00','card','45 Smouha, Alexandria'),
(4,NULL,'2026-12-08 21:10:00','card','8 Stanley, Alexandria');

INSERT INTO order_items (order_id,product_id,quantity) VALUES
(1,1,1),(1,3,1),(1,12,2),
(2,10,1),
(3,5,1),(3,8,1),
(4,6,1),(4,13,2),
(5,9,1),(5,12,1),(5,3,2);

UPDATE orders o SET subtotal = (SELECT SUM(unit_price*quantity) FROM order_items WHERE order_id=o.order_id);
UPDATE orders o LEFT JOIN promo_codes p ON p.promo_id=o.promo_id
   SET o.discount_amount = ROUND(o.subtotal*COALESCE(p.discount_pct,0)/100,2),
       o.total = o.subtotal - ROUND(o.subtotal*COALESCE(p.discount_pct,0)/100,2);

-- Supplier orders: one already received (history), one pending for a low-stock product
INSERT INTO supplier_orders (supplier_id,created_by,status,ordered_at,received_at) VALUES
(1,1,'received','2026-09-20 10:00:00','2026-09-27 12:00:00'),
(1,1,'pending','2026-12-10 09:30:00',NULL);
INSERT INTO supplier_order_items VALUES (1,1,30,60.00),(1,3,40,38.00),(2,4,25,52.00);

INSERT INTO cart_items VALUES (2,4,1),(2,11,1),(4,7,1);
