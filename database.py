import sqlite3
import time
import csv
import io

DB_NAME = "shop.db"

def conn():
    return sqlite3.connect(DB_NAME)

def init_db():
    db = conn(); c = db.cursor()
    # Users & Balance
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (id INTEGER PRIMARY KEY,
                  username TEXT,
                  balance REAL DEFAULT 0,
                  total_spent REAL DEFAULT 0,
                  language TEXT DEFAULT 'vi')''')
    
    # Categories (Supports Sub-categories via parent_id)
    c.execute('''CREATE TABLE IF NOT EXISTS categories
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  name TEXT NOT NULL,
                  parent_id INTEGER DEFAULT 0)''')

    # Carts
    c.execute('''CREATE TABLE IF NOT EXISTS carts
                 (user_id INTEGER,
                  product_id INTEGER,
                  qty INTEGER DEFAULT 1,
                  PRIMARY KEY(user_id, product_id))''')
    
    # Products
    c.execute('''CREATE TABLE IF NOT EXISTS products
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  name TEXT NOT NULL,
                  price_usdt REAL DEFAULT 0,
                  price_vnd INTEGER DEFAULT 0,
                  type TEXT NOT NULL,
                  description TEXT DEFAULT '',
                  category_id INTEGER)''')

    # Stock
    c.execute('''CREATE TABLE IF NOT EXISTS stock
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  product_id INTEGER NOT NULL,
                  data TEXT NOT NULL,
                  sold INTEGER DEFAULT 0,
                  order_id INTEGER)''')

    # Orders
    c.execute('''CREATE TABLE IF NOT EXISTS orders
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id INTEGER,
                  amount_usdt REAL DEFAULT 0,
                  amount_vnd INTEGER DEFAULT 0,
                  pay_method TEXT DEFAULT 'BALANCE',
                  status TEXT DEFAULT 'pending',
                  created_at INTEGER,
                  tx_hash TEXT,
                  admin_notified INTEGER DEFAULT 0)''')

    # Order Items
    c.execute('''CREATE TABLE IF NOT EXISTS order_items
                 (order_id INTEGER,
                  product_id INTEGER,
                  qty INTEGER,
                  price_usdt REAL DEFAULT 0,
                  price_vnd INTEGER DEFAULT 0)''')

    # Migrations
    migrations = [
        "ALTER TABLE categories ADD COLUMN parent_id INTEGER DEFAULT 0",
        "ALTER TABLE products ADD COLUMN category_id INTEGER",
        "ALTER TABLE orders ADD COLUMN amount_usdt REAL DEFAULT 0",
        "ALTER TABLE users ADD COLUMN total_spent REAL DEFAULT 0",
        "ALTER TABLE users ADD COLUMN language TEXT DEFAULT 'vi'"
    ]
    for sql in migrations:
        try: c.execute(sql); db.commit()
        except: pass
    db.close()

# --- CATEGORIES ---
def add_category(name, parent_id=0):
    db = conn(); c = db.cursor()
    c.execute("INSERT INTO categories(name, parent_id) VALUES(?,?)", (name, parent_id))
    db.commit(); db.close()

def list_categories(parent_id=0):
    db = conn(); c = db.cursor()
    c.execute("SELECT * FROM categories WHERE parent_id=? ORDER BY id ASC", (parent_id,))
    rows = c.fetchall(); db.close(); return rows

def get_category(cid):
    db = conn(); c = db.cursor()
    c.execute("SELECT * FROM categories WHERE id=?", (cid,))
    row = c.fetchone(); db.close(); return row

def delete_category(cid):
    db = conn(); c = db.cursor()
    c.execute("DELETE FROM categories WHERE id=?", (cid,))
    c.execute("UPDATE products SET category_id=NULL WHERE category_id=?", (cid,))
    db.commit(); db.close()

# --- PRODUCTS ---
def add_product(name, p_usdt, p_vnd, ptype, desc, cid):
    db = conn(); c = db.cursor()
    c.execute("INSERT INTO products(name,price_usdt,price_vnd,type,description,category_id) VALUES(?,?,?,?,?,?)",
              (name, p_usdt, p_vnd, ptype, desc, cid))
    db.commit(); pid = c.lastrowid; db.close(); return pid

def list_products_by_cat(cid):
    db = conn(); c = db.cursor()
    c.execute("SELECT id,name,price_usdt,price_vnd,type,description FROM products WHERE category_id=?", (cid,))
    rows = c.fetchall(); db.close(); return rows

def list_all_users():
    db = conn(); c = db.cursor()
    c.execute("SELECT id FROM users")
    rows = c.fetchall(); db.close(); return [r[0] for r in rows]

def list_all_products():
    db = conn(); c = db.cursor()
    c.execute("SELECT p.id, p.name, c.name as cat_name FROM products p LEFT JOIN categories c ON p.category_id = c.id")
    rows = c.fetchall(); db.close(); return rows

def get_product_simple(pid):
    db = conn(); c = db.cursor()
    c.execute("SELECT id, name FROM products WHERE id=?", (pid,))
    row = c.fetchone(); db.close(); return row

def delete_product(pid):
    db = conn(); c = db.cursor()
    c.execute("DELETE FROM products WHERE id=?", (pid,))
    c.execute("DELETE FROM stock WHERE product_id=?", (pid,))
    db.commit(); db.close()

def list_all_users():
    db = conn(); c = db.cursor()
    c.execute("SELECT id FROM users")
    rows = c.fetchall(); db.close(); return [r[0] for r in rows]

def get_product_simple(pid):
    db = conn(); c = db.cursor()
    c.execute("SELECT id, name, category_id FROM products WHERE id=?", (pid,))
    row = c.fetchone(); db.close(); return row

def get_product(pid):
    db = conn(); c = db.cursor()
    c.execute("SELECT id,name,price_usdt,price_vnd,type,description,category_id FROM products WHERE id=?", (pid,))
    row = c.fetchone(); db.close(); row_list = list(row) if row else None; return row_list

def list_products_by_cat_admin(cid):
    db = conn(); c = db.cursor()
    c.execute("SELECT id,name FROM products WHERE category_id=?", (cid,))
    rows = c.fetchall(); db.close(); return rows

# --- STOCK ---
def add_stock(pid, data):
    db = conn(); c = db.cursor(); c.execute("INSERT INTO stock(product_id,data) VALUES(?,?)", (pid, data))
    db.commit(); db.close()

def stock_count(pid):
    db = conn(); c = db.cursor(); c.execute("SELECT COUNT(*) FROM stock WHERE product_id=? AND sold=0", (pid,))
    n = c.fetchone()[0]; db.close(); return n

# --- USERS & BALANCE ---
def get_user(uid, username=""):
    db = conn(); c = db.cursor()
    c.execute("SELECT id,username,balance,total_spent,language FROM users WHERE id=?", (uid,))
    user = c.fetchone()
    if not user:
        c.execute("INSERT INTO users(id,username,balance,total_spent,language) VALUES(?,?,0,0,'vi')", (uid, username))
        db.commit()
        user = (uid, username, 0, 0, 'vi')
    db.close(); return user

def update_balance(uid, amount):
    db = conn(); c = db.cursor()
    c.execute("UPDATE users SET balance = balance + ? WHERE id=?", (amount, uid))
    db.commit(); db.close()

def get_lang(uid):
    db = conn(); c = db.cursor()
    c.execute("SELECT language FROM users WHERE id=?", (uid,))
    row = c.fetchone(); db.close()
    return row[0] if row and row[0] else 'vi'

def set_lang(uid, lang):
    get_user(uid)
    db = conn(); c = db.cursor()
    c.execute("UPDATE users SET language=? WHERE id=?", (lang, uid))
    db.commit(); db.close()

# --- ORDERS ---
def create_order_balance(uid, pid, qty, price_usdt, price_vnd):
    db = conn(); c = db.cursor()
    # Deduct balance
    c.execute("UPDATE users SET balance = balance - ?, total_spent = total_spent + ? WHERE id=?", (price_vnd, price_vnd, uid))
    # Create order
    c.execute("INSERT INTO orders(user_id,amount_vnd,pay_method,status,created_at) VALUES(?,?,?,?,?)",
              (uid, price_vnd, 'BALANCE', 'paid', int(time.time())))
    oid = c.lastrowid
    c.execute("INSERT INTO order_items(order_id,product_id,qty,price_usdt,price_vnd) VALUES(?,?,?,?,?)",
              (oid, pid, qty, price_usdt, price_vnd))
    db.commit(); db.close(); return oid

def create_order_product(uid, pid, method):
    p = get_product(pid)
    if not p: return None, 0
    db = conn(); c = db.cursor()
    amount_usdt = float(p[2] or 0)
    amount_vnd = int(p[3] or 0)
    c.execute("INSERT INTO orders(user_id,amount_usdt,amount_vnd,pay_method,status,created_at) VALUES(?,?,?,?,?,?)",
              (uid, amount_usdt, amount_vnd, method, 'pending', int(time.time())))
    oid = c.lastrowid
    if method == 'USDT':
        amount_usdt = round(amount_usdt + (oid / 100000), 6)
        c.execute("UPDATE orders SET amount_usdt=? WHERE id=?", (amount_usdt, oid))
    c.execute("INSERT INTO order_items(order_id,product_id,qty,price_usdt,price_vnd) VALUES(?,?,?,?,?)",
              (oid, pid, 1, amount_usdt, amount_vnd))
    db.commit(); db.close()
    return oid, (amount_usdt if method == 'USDT' else amount_vnd)

def list_orders(limit=20):
    db = conn(); c = db.cursor()
    c.execute("SELECT id,user_id,amount_vnd,pay_method,status,created_at FROM orders ORDER BY id DESC LIMIT ?", (limit,))
    rows = c.fetchall(); db.close(); return rows

def get_stats():
    db = conn(); c = db.cursor()
    c.execute("SELECT SUM(amount_vnd) FROM orders WHERE status='paid'")
    total_vnd = c.fetchone()[0] or 0
    c.execute("SELECT COUNT(*) FROM orders WHERE status='paid'")
    total_orders = c.fetchone()[0] or 0
    c.execute("SELECT COUNT(*) FROM users")
    total_users = c.fetchone()[0] or 0
    db.close(); return total_vnd, total_orders, total_users

def export_revenue_csv():
    db = conn(); c = db.cursor()
    c.execute("SELECT id, user_id, amount_vnd, pay_method, status, datetime(created_at, 'unixepoch') FROM orders WHERE status='paid'")
    rows = c.fetchall()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['ID Đơn', 'User ID', 'Số tiền (VND)', 'PTTT', 'Trạng thái', 'Thời gian'])
    writer.writerows(rows)
    db.close(); return output.getvalue()

def get_stale_vietqr_orders(seconds=120):
    cutoff = int(time.time()) - seconds
    db = conn(); c = db.cursor()
    c.execute("SELECT id,user_id,amount_vnd,created_at FROM orders WHERE status='pending' AND pay_method='VIETQR' AND admin_notified=0 AND created_at<=?", (cutoff,))
    rows = c.fetchall(); db.close(); return rows

def mark_admin_notified(order_id):
    db = conn(); c = db.cursor(); c.execute("UPDATE orders SET admin_notified=1 WHERE id=?", (order_id,)); db.commit(); db.close()

def update_order_paid(order_id, tx_hash):
    db = conn(); c = db.cursor(); c.execute("UPDATE orders SET status='paid',tx_hash=? WHERE id=?", (tx_hash, order_id)); db.commit(); db.close()

def get_order_by_code(code):
    try: oid = int(str(code).upper().replace('DH','').strip())
    except: return None
    db = conn(); c = db.cursor(); c.execute("SELECT id,user_id,amount_usdt,amount_vnd,pay_method,status,created_at,tx_hash FROM orders WHERE id=?", (oid,))
    row = c.fetchone(); db.close(); return row

def get_order_items(order_id):
    db = conn(); c = db.cursor()
    c.execute('''SELECT oi.product_id,p.name,p.type,oi.qty,oi.price_vnd FROM order_items oi JOIN products p ON p.id=oi.product_id WHERE oi.order_id=?''', (order_id,))
    rows = c.fetchall(); db.close(); return rows

def reserve_and_deliver(order_id):
    items = get_order_items(order_id)
    deliveries = []
    db = conn(); c = db.cursor()
    for pid, name, ptype, qty, price in items:
        c.execute("SELECT id,data FROM stock WHERE product_id=? AND sold=0 LIMIT ?", (pid, qty))
        stocks = c.fetchall()
        for sid, data in stocks:
            c.execute("UPDATE stock SET sold=1,order_id=? WHERE id=?", (order_id, sid))
            deliveries.append((name, ptype, data))
    db.commit(); db.close(); return deliveries

def get_pending_orders():
    db = conn(); c = db.cursor()
    c.execute("SELECT id,user_id,amount_usdt,status,created_at,tx_hash FROM orders WHERE status='pending' AND pay_method='USDT'")
    rows = c.fetchall(); db.close(); return rows

def cancel_stale_orders(minutes=5):
    cutoff = int(time.time()) - (minutes * 60)
    db = conn(); c = db.cursor()
    # Tìm các đơn pending quá 5 phút
    c.execute("SELECT id, user_id FROM orders WHERE status='pending' AND created_at <= ?", (cutoff,))
    stale_orders = c.fetchall()
    for oid, uid in stale_orders:
        c.execute("UPDATE orders SET status='cancelled' WHERE id=?", (oid,))
    db.commit(); db.close()
    return stale_orders

def add_to_cart(user_id, pid, qty=1):
    db = conn(); c = db.cursor()
    c.execute("INSERT INTO carts(user_id,product_id,qty) VALUES(?,?,?) ON CONFLICT(user_id,product_id) DO UPDATE SET qty=qty+excluded.qty", (user_id, pid, qty))
    db.commit(); db.close()

def clear_cart(user_id):
    db = conn(); c = db.cursor(); c.execute("DELETE FROM carts WHERE user_id=?", (user_id,)); db.commit(); db.close()

def get_cart(user_id):
    db = conn(); c = db.cursor()
    c.execute('''SELECT p.id,p.name,p.price_usdt,p.price_vnd,p.type,c.qty FROM carts c JOIN products p ON p.id=c.product_id WHERE c.user_id=?''', (user_id,))
    rows = c.fetchall(); db.close(); return rows
