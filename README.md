# Respawn Gear: E-Commerce Order Processing System

Introduction to Database Systems, Fall 2026. Alexandria National University, Faculty of Engineering (Dr. Yasser Fouad).

## Team
| Name | ID | Role |
|---|---|---|
| Amir Ehab Madih | 2304022 | Backend (Flask `app.py`), sample data, environment setup |
| Hussin Muhammed Elnakib | 2304272 | Database design (DDL), frontend templates, documentation |

Gaming-gear online store. Flask + MySQL 8.0.16+ (needed for CHECK constraints).

## Run it
1. Install MySQL 8 and Python 3.10+.
2. Create the database, tables, triggers and sample data (this drops and recreates `gaming_store`):
   ```
   mysql -u root -p < database_DDL.sql
   mysql -u root -p < database_DML.sql
   ```
   (In DBeaver: open each file and press Alt+X, answer "Yes To All" to the UPDATE warning.)
3. Install the website's dependencies:
   ```
   cd website
   python -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```
4. Configure the database login: copy `website/.env.example` to `website/.env` and put your MySQL password in `DB_PASSWORD` (change `DB_USER` if it is not `root`). The `.env` file is git-ignored, so your password is never uploaded.
5. Start the site and open http://127.0.0.1:5000
   ```
   python app.py
   ```

## Demo accounts
| Role | Email | Password |
|---|---|---|
| Admin | admin@gamingstore.com | admin123 |
| Customer | sara@example.com / omar@example.com / nour@example.com | cust123 |

## Demo script (every feature)
- Customer: search "mouse" -> add to cart -> change quantity -> checkout, type `SAVE10` and click Apply to preview the discount -> Pay -> My orders. Cancel a paid order and check that its items return to stock. Try `EXPIRED20` (rejected) and the out-of-stock Webcam (cannot be added).
- Admin: Products (add/edit) -> Stock (low items; reorder; confirm arrival raises stock) -> Promo codes (create, pause) -> Reports.

## Layout
`database_DDL.sql` schema, constraints, triggers | `database_DML.sql` sample data | `website/` Flask app (`.env.example` shows the settings) | `report.pdf` design report
