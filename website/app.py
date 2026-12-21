import os
from functools import wraps
import mysql.connector
from flask import Flask, render_template, request, redirect, url_for, session, flash, g
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash, check_password_hash

load_dotenv()  # reads website/.env (DB_USER, DB_PASSWORD, ...)
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-me")
DB = dict(host=os.environ.get("DB_HOST", "localhost"), user=os.environ.get("DB_USER", "root"),
          password=os.environ.get("DB_PASSWORD", ""), database=os.environ.get("DB_NAME", "gaming_store"))


def db():
    if "db" not in g:
        g.db = mysql.connector.connect(**DB, autocommit=True)
    return g.db


@app.teardown_appcontext
def close_db(_):
    c = g.pop("db", None)
    if c:
        c.close()


def q(sql, args=(), one=False, write=False):
    """Run one statement. Reads return rows; writes auto-commit and return lastrowid."""
    cur = db().cursor(dictionary=True)
    try:
        cur.execute(sql, args)
        if write:
            db().commit()
            return cur.lastrowid
        return cur.fetchone() if one else cur.fetchall()
    finally:
        cur.close()


def login_required(f):
    @wraps(f)
    def w(*a, **k):
        if "uid" not in session:
            flash("Please log in first.")
            return redirect(url_for("login"))
        return f(*a, **k)
    return w


def admin_required(f):
    @wraps(f)
    @login_required
    def w(*a, **k):
        if session.get("role") != "admin":
            flash("Admins only.")
            return redirect(url_for("index"))
        return f(*a, **k)
    return w


@app.context_processor
def inject():
    n = 0
    if session.get("role") == "customer":
        n = q("SELECT COALESCE(SUM(quantity),0) n FROM cart_items WHERE user_id=%s", (session["uid"],), one=True)["n"]
    return dict(cart_count=n)


# ---------- C1 Account ----------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = request.form
        try:
            q("INSERT INTO users(full_name,email,password_hash,phone,address) VALUES(%s,%s,%s,%s,%s)",
              (f["full_name"], f["email"].lower(), generate_password_hash(f["password"]), f["phone"], f["address"]), write=True)
            flash("Account created. Please log in.")
            return redirect(url_for("login"))
        except mysql.connector.Error as e:
            db().rollback()
            flash("Email already registered." if e.errno == 1062 else f"Could not sign up: {e.msg}")
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = q("SELECT * FROM users WHERE email=%s", (request.form["email"].lower(),), one=True)
        if u and check_password_hash(u["password_hash"], request.form["password"]):
            session.clear()
            session.update(uid=u["user_id"], name=u["full_name"], role=u["role"])
            return redirect(url_for("admin_stock" if u["role"] == "admin" else "index"))
        flash("Wrong email or password.")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        f = request.form
        q("UPDATE users SET full_name=%s, phone=%s, address=%s WHERE user_id=%s",
          (f["full_name"], f["phone"], f["address"], session["uid"]), write=True)
        if f.get("password"):
            q("UPDATE users SET password_hash=%s WHERE user_id=%s",
              (generate_password_hash(f["password"]), session["uid"]), write=True)
        session["name"] = f["full_name"]
        flash("Profile updated.")
    return render_template("profile.html", u=q("SELECT * FROM users WHERE user_id=%s", (session["uid"],), one=True))


# ---------- C2 Search ----------
@app.route("/")
def index():
    s, c = request.args.get("q", ""), request.args.get("cat", "")
    sql = ("SELECT p.*, c.name AS category FROM products p JOIN categories c USING(category_id) "
           "WHERE (p.is_active OR %s) AND (p.name LIKE %s OR p.description LIKE %s)")
    args = [session.get("role") == "admin", f"%{s}%", f"%{s}%"]
    if c:
        sql += " AND p.category_id=%s"
        args.append(c)
    return render_template("index.html", products=q(sql + " ORDER BY p.name", args),
                           cats=q("SELECT * FROM categories ORDER BY name"), s=s, c=c)


# ---------- C3 Cart ----------
def cart_items():
    return q("SELECT ci.product_id, p.name, p.price, p.stock_qty, ci.quantity, p.price*ci.quantity AS line "
             "FROM cart_items ci JOIN products p USING(product_id) WHERE ci.user_id=%s ORDER BY p.name", (session["uid"],))


@app.route("/cart")
@login_required
def cart():
    items = cart_items()
    return render_template("cart.html", items=items, total=sum(i["line"] for i in items))


@app.post("/cart/add/<int:pid>")
@login_required
def cart_add(pid):
    p = q("SELECT stock_qty, is_active FROM products WHERE product_id=%s", (pid,), one=True)
    if session["role"] != "customer" or not p or not p["is_active"] or p["stock_qty"] < 1:
        flash("This product can't be added to the cart.")
    else:
        q("INSERT INTO cart_items(user_id,product_id,quantity) VALUES(%s,%s,1) "
          "ON DUPLICATE KEY UPDATE quantity=LEAST(quantity+1,%s)", (session["uid"], pid, p["stock_qty"]), write=True)
        flash("Added to cart.")
    return redirect(request.referrer or url_for("index"))


@app.post("/cart/update/<int:pid>")
@login_required
def cart_update(pid):
    n = int(request.form["quantity"])
    if n <= 0:
        q("DELETE FROM cart_items WHERE user_id=%s AND product_id=%s", (session["uid"], pid), write=True)
    else:
        q("UPDATE cart_items ci JOIN products p USING(product_id) SET ci.quantity=LEAST(%s,p.stock_qty) "
          "WHERE ci.user_id=%s AND ci.product_id=%s", (n, session["uid"], pid), write=True)
    return redirect(url_for("cart"))


def find_promo(code):
    p = q("SELECT * FROM promo_codes WHERE code=%s AND is_active AND CURDATE() BETWEEN valid_from AND valid_to", (code,), one=True)
    if p and p["max_uses"] is not None:
        used = q("SELECT COUNT(*) n FROM orders WHERE promo_id=%s AND status<>'cancelled'", (p["promo_id"],), one=True)["n"]
        if used >= p["max_uses"]:
            return None
    return p


# ---------- C4 Checkout (single transaction) ----------
@app.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    uid = session["uid"]
    items = cart_items()
    if not items:
        flash("Your cart is empty.")
        return redirect(url_for("cart"))
    subtotal = sum(i["line"] for i in items)
    user = q("SELECT address FROM users WHERE user_id=%s", (uid,), one=True)
    code = request.form.get("promo", "").strip().upper()
    promo = find_promo(code) if code else None
    disc = round(subtotal * promo["discount_pct"] / 100, 2) if promo else 0
    ctx = dict(items=items, subtotal=subtotal, code=code if promo else "", promo=promo, discount=disc, total=subtotal - disc,
               address=request.form.get("address") or user["address"] or "", payment=request.form.get("payment", "card"))
    if request.method == "POST" and request.form.get("action") == "apply":
        flash(f"Code {code} applied: {promo['discount_pct']}% off." if promo else
              ("That promo code is invalid, expired or fully used." if code else "Enter a promo code first."))
        return render_template("checkout.html", **ctx)
    if request.method == "POST":
        if code and not promo:
            flash("That promo code is invalid, expired or fully used.")
            return render_template("checkout.html", **ctx)
        conn, cur = db(), db().cursor()
        try:
            conn.start_transaction()
            cur.execute("INSERT INTO orders(user_id,promo_id,payment_method,shipping_address) VALUES(%s,%s,%s,%s)",
                        (uid, promo["promo_id"] if promo else None, request.form["payment"], request.form["address"]))
            oid = cur.lastrowid
            # triggers check stock, snapshot price and deduct stock for every row
            cur.execute("INSERT INTO order_items(order_id,product_id,quantity) "
                        "SELECT %s,product_id,quantity FROM cart_items WHERE user_id=%s", (oid, uid))
            cur.execute("SELECT SUM(unit_price*quantity) FROM order_items WHERE order_id=%s", (oid,))
            sub = cur.fetchone()[0]
            disc = round(sub * promo["discount_pct"] / 100, 2) if promo else 0
            cur.execute("UPDATE orders SET subtotal=%s, discount_amount=%s, total=%s WHERE order_id=%s",
                        (sub, disc, sub - disc, oid))
            cur.execute("DELETE FROM cart_items WHERE user_id=%s", (uid,))
            conn.commit()
            flash(f"Payment received. Order #{oid} is confirmed.")
            return redirect(url_for("orders"))
        except mysql.connector.Error as e:
            conn.rollback()
            flash(f"Checkout failed, nothing was charged: {e.msg}")
            return redirect(url_for("cart"))
        finally:
            cur.close()
    return render_template("checkout.html", **ctx)


# ---------- C5 Orders ----------
@app.route("/orders")
@login_required
def orders():
    rows = q("SELECT o.*, pc.code FROM orders o LEFT JOIN promo_codes pc USING(promo_id) "
             "WHERE o.user_id=%s ORDER BY o.order_date DESC", (session["uid"],))
    for o in rows:
        o["items"] = q("SELECT p.name, oi.quantity, oi.unit_price FROM order_items oi JOIN products p USING(product_id) "
                       "WHERE oi.order_id=%s", (o["order_id"],))
    return render_template("orders.html", orders=rows)


@app.post("/orders/<int:oid>/cancel")
@login_required
def order_cancel(oid):
    o = q("SELECT status FROM orders WHERE order_id=%s AND user_id=%s", (oid, session["uid"]), one=True)
    if not o or o["status"] != "paid":
        flash("This order can't be cancelled.")
    else:
        q("UPDATE orders SET status='cancelled' WHERE order_id=%s AND user_id=%s", (oid, session["uid"]), write=True)  # trigger restores stock
        flash(f"Order #{oid} cancelled. Its items are back in stock.")
    return redirect(url_for("orders"))


# ---------- A1 Products ----------
def product_form_data():
    f = request.form
    return (f["name"], f["description"], f["category_id"], f["supplier_id"], f["price"],
            f["reorder_level"], f["reorder_qty"], "is_active" in f)


@app.route("/admin/products", methods=["GET", "POST"])
@admin_required
def admin_products():
    if request.method == "POST":
        try:
            q("INSERT INTO products(name,description,category_id,supplier_id,price,reorder_level,reorder_qty,is_active,stock_qty) "
              "VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)", product_form_data() + (request.form.get("stock_qty", 0),), write=True)
            flash("Product added.")
        except mysql.connector.Error as e:
            db().rollback()
            flash(f"Could not add product: {e.msg}")
    return render_template("admin_products.html", p=None, products=q("SELECT p.*, c.name AS category FROM products p JOIN categories c USING(category_id) ORDER BY p.product_id"),
                           cats=q("SELECT * FROM categories"), sups=q("SELECT * FROM suppliers"))


@app.route("/admin/products/<int:pid>", methods=["GET", "POST"])
@admin_required
def admin_product_edit(pid):
    if request.method == "POST":
        try:
            q("UPDATE products SET name=%s,description=%s,category_id=%s,supplier_id=%s,price=%s,reorder_level=%s,"
              "reorder_qty=%s,is_active=%s WHERE product_id=%s", product_form_data() + (pid,), write=True)
            flash("Product updated.")
            return redirect(url_for("admin_products"))
        except mysql.connector.Error as e:
            db().rollback()
            flash(f"Could not update product: {e.msg}")
    return render_template("admin_products.html", p=q("SELECT * FROM products WHERE product_id=%s", (pid,), one=True),
                           products=[], cats=q("SELECT * FROM categories"), sups=q("SELECT * FROM suppliers"))


# ---------- A2 + A3 Stock and supplier orders ----------
@app.route("/admin/stock")
@admin_required
def admin_stock():
    low = q("SELECT p.*, s.name AS supplier, (SELECT COUNT(*) FROM supplier_order_items i JOIN supplier_orders o USING(so_id) "
            "WHERE i.product_id=p.product_id AND o.status='pending') AS on_order "
            "FROM products p JOIN suppliers s USING(supplier_id) WHERE p.is_active AND p.stock_qty<=p.reorder_level ORDER BY p.stock_qty")
    sos = q("SELECT o.*, s.name AS supplier, GROUP_CONCAT(CONCAT(p.name,' x',i.quantity) SEPARATOR ', ') AS items "
            "FROM supplier_orders o JOIN suppliers s USING(supplier_id) JOIN supplier_order_items i USING(so_id) "
            "JOIN products p USING(product_id) GROUP BY o.so_id ORDER BY o.status='pending' DESC, o.ordered_at DESC")
    return render_template("admin_stock.html", low=low, sos=sos)


@app.post("/admin/reorder/<int:pid>")
@admin_required
def admin_reorder(pid):
    conn, cur = db(), db().cursor()
    try:
        conn.start_transaction()
        cur.execute("INSERT INTO supplier_orders(supplier_id,created_by) SELECT supplier_id,%s FROM products WHERE product_id=%s",
                    (session["uid"], pid))
        so = cur.lastrowid
        cur.execute("INSERT INTO supplier_order_items SELECT %s,product_id,reorder_qty,ROUND(price*0.7,2) FROM products WHERE product_id=%s",
                    (so, pid))
        conn.commit()
        flash(f"Supplier order #{so} created.")
    except mysql.connector.Error as e:
        conn.rollback()
        flash(f"Reorder failed: {e.msg}")
    finally:
        cur.close()
    return redirect(url_for("admin_stock"))


@app.post("/admin/receive/<int:so>")
@admin_required
def admin_receive(so):
    try:
        q("UPDATE supplier_orders SET status='received' WHERE so_id=%s AND status='pending'", (so,), write=True)  # trigger adds stock
        flash(f"Supplier order #{so} received. Stock updated.")
    except mysql.connector.Error as e:
        db().rollback()
        flash(e.msg)
    return redirect(url_for("admin_stock"))


# ---------- A4 Promo codes ----------
@app.route("/admin/promos", methods=["GET", "POST"])
@admin_required
def admin_promos():
    if request.method == "POST":
        f = request.form
        try:
            q("INSERT INTO promo_codes(code,discount_pct,valid_from,valid_to,max_uses) VALUES(%s,%s,%s,%s,%s)",
              (f["code"].strip().upper(), f["discount_pct"], f["valid_from"], f["valid_to"], f["max_uses"] or None), write=True)
            flash("Promo code created.")
        except mysql.connector.Error as e:
            db().rollback()
            flash(f"Could not create code: {e.msg}")
    return render_template("admin_promos.html", promos=q("SELECT * FROM promo_codes ORDER BY promo_id DESC"))


@app.post("/admin/promos/<int:pid>/toggle")
@admin_required
def promo_toggle(pid):
    q("UPDATE promo_codes SET is_active = NOT is_active WHERE promo_id=%s", (pid,), write=True)
    return redirect(url_for("admin_promos"))


# ---------- A5 Reports ----------
@app.route("/admin/reports")
@admin_required
def admin_reports():
    paid = "o.status='paid'"
    r = dict(
        sales=q(f"SELECT DATE(order_date) AS day, COUNT(*) AS orders, SUM(total) AS revenue FROM orders o WHERE {paid} GROUP BY day ORDER BY day DESC"),
        customers=q(f"SELECT u.full_name, u.email, COUNT(*) AS orders, SUM(o.total) AS spent FROM orders o JOIN users u USING(user_id) WHERE {paid} GROUP BY u.user_id ORDER BY spent DESC LIMIT 5"),
        best=q(f"SELECT p.name, SUM(oi.quantity) AS units, SUM(oi.quantity*oi.unit_price) AS revenue FROM order_items oi JOIN orders o USING(order_id) JOIN products p USING(product_id) WHERE {paid} GROUP BY p.product_id ORDER BY units DESC, revenue DESC LIMIT 5"),
        pending=q("SELECT o.so_id, s.name AS supplier, o.ordered_at, GROUP_CONCAT(CONCAT(p.name,' x',i.quantity) SEPARATOR ', ') AS items FROM supplier_orders o JOIN suppliers s USING(supplier_id) JOIN supplier_order_items i USING(so_id) JOIN products p USING(product_id) WHERE o.status='pending' GROUP BY o.so_id"),
        promos=q("SELECT pc.code, pc.discount_pct, pc.max_uses, COUNT(o.order_id) AS uses, COALESCE(SUM(o.discount_amount),0) AS given FROM promo_codes pc LEFT JOIN orders o ON o.promo_id=pc.promo_id AND o.status='paid' GROUP BY pc.promo_id ORDER BY uses DESC"),
    )
    low = q("SELECT COUNT(*) n FROM products WHERE is_active AND stock_qty<=reorder_level", one=True)["n"]
    return render_template("admin_reports.html", low=low, total=sum(d["revenue"] for d in r["sales"]) if r["sales"] else 0, **r)


if __name__ == "__main__":
    app.run(debug=True)
