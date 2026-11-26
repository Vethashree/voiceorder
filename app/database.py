"""
Database layer — SQLite (built into Python, nothing to install).

Tables
------
shops        (id, name, area, phone, aliases)
salesmen     (id, name, phone)
products     (id, name, unit, price, gst_rate, stock, reorder_level, aliases)
orders       (id, shop_id, salesman_id, raw_text, status, lat, lng,
              subtotal, gst, total, created_at)
order_items  (id, order_id, product_id, qty, unit, price, gst_rate, line_total)

Order status flow:  new -> packed -> dispatched -> delivered
                    (new/packed can also become "cancelled", which restocks)
"""
import json
import random
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import seed

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "voiceorder.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS shops (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    name    TEXT NOT NULL UNIQUE,
    area    TEXT,
    phone   TEXT,
    aliases TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS salesmen (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    name  TEXT NOT NULL,
    phone TEXT
);
CREATE TABLE IF NOT EXISTS products (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL UNIQUE,
    unit          TEXT NOT NULL,
    price         REAL NOT NULL CHECK (price >= 0),
    gst_rate      REAL NOT NULL DEFAULT 0,
    stock         REAL NOT NULL DEFAULT 0 CHECK (stock >= 0),
    reorder_level REAL NOT NULL DEFAULT 0,
    aliases       TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS orders (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id     INTEGER NOT NULL REFERENCES shops(id),
    salesman_id INTEGER NOT NULL REFERENCES salesmen(id),
    raw_text    TEXT,
    status      TEXT NOT NULL DEFAULT 'new',
    lat         REAL,
    lng         REAL,
    subtotal    REAL NOT NULL,
    gst         REAL NOT NULL,
    total       REAL NOT NULL,
    created_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS order_items (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id   INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    product_id INTEGER NOT NULL REFERENCES products(id),
    qty        REAL NOT NULL CHECK (qty > 0),
    unit       TEXT NOT NULL,
    price      REAL NOT NULL,
    gst_rate   REAL NOT NULL,
    line_total REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_orders_created ON orders(created_at);
CREATE INDEX IF NOT EXISTS idx_items_order ON order_items(order_id);
"""

# Always use Indian time, even when the server runs in another time zone
# (cloud servers like Render use UTC, which would put order times 5.5 hours off).
IST = timezone(timedelta(hours=5, minutes=30), "IST")


def now_ist() -> datetime:
    return datetime.now(IST).replace(tzinfo=None)


STATUS_FLOW = {
    "new": {"packed", "cancelled"},
    "packed": {"dispatched", "cancelled"},
    "dispatched": {"delivered"},
    "delivered": set(),
    "cancelled": set(),
}


class OrderError(Exception):
    """Raised for problems the user can fix (bad shop, not enough stock ...)."""


# ---------------------------------------------------------------------------
# Connection helpers
# ---------------------------------------------------------------------------

@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def now_str() -> str:
    return now_ist().strftime("%Y-%m-%d %H:%M:%S")


def init_db(with_demo_orders: bool = True):
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        if conn.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
            _seed(conn, with_demo_orders)


def _seed(conn, with_demo_orders: bool):
    conn.executemany("INSERT INTO salesmen (name, phone) VALUES (?, ?)", seed.SALESMEN)
    conn.executemany(
        "INSERT INTO shops (name, area, phone, aliases) VALUES (?, ?, ?, ?)",
        [(n, a, p, json.dumps(al, ensure_ascii=False)) for n, a, p, al in seed.SHOPS],
    )
    conn.executemany(
        "INSERT INTO products (name, unit, price, gst_rate, stock, reorder_level, aliases) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(n, u, pr, g, s, r, json.dumps(al, ensure_ascii=False))
         for n, u, pr, g, s, r, al in seed.PRODUCTS],
    )
    if with_demo_orders:
        _seed_demo_orders(conn)


def _seed_demo_orders(conn):
    """Fake order history for the last 7 days, so the dashboard has charts on day one.
    Selvam Kirana only ordered long ago, so it shows up as an 'inactive shop'."""
    rng = random.Random(42)
    products = [dict(r) for r in conn.execute("SELECT * FROM products")]
    shop_ids = [r[0] for r in conn.execute("SELECT id FROM shops WHERE name != 'Selvam Kirana'")]
    selvam = conn.execute("SELECT id FROM shops WHERE name = 'Selvam Kirana'").fetchone()[0]
    salesman_ids = [r[0] for r in conn.execute("SELECT id FROM salesmen")]

    for days_ago in range(7, 0, -1):
        for _ in range(rng.randint(3, 6)):
            shop = selvam if days_ago == 7 and _ == 0 else rng.choice(shop_ids)
            when = now_ist() - timedelta(days=days_ago, hours=rng.randint(0, 8))
            picks = rng.sample(products, rng.randint(2, 4))
            lines = [(p, rng.choice([2, 3, 5, 10])) for p in picks]
            _insert_order(conn, shop, rng.choice(salesman_ids), lines, "demo order",
                          "delivered", None, None, when.strftime("%Y-%m-%d %H:%M:%S"))


def _insert_order(conn, shop_id, salesman_id, lines, raw_text, status, lat, lng, created_at):
    subtotal = sum(p["price"] * q for p, q in lines)
    gst = sum(p["price"] * q * p["gst_rate"] / 100 for p, q in lines)
    cur = conn.execute(
        "INSERT INTO orders (shop_id, salesman_id, raw_text, status, lat, lng, "
        "subtotal, gst, total, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (shop_id, salesman_id, raw_text, status, lat, lng,
         round(subtotal, 2), round(gst, 2), round(subtotal + gst, 2), created_at),
    )
    order_id = cur.lastrowid
    for p, q in lines:
        conn.execute(
            "INSERT INTO order_items (order_id, product_id, qty, unit, price, gst_rate, line_total) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (order_id, p["id"], q, p["unit"], p["price"], p["gst_rate"], round(p["price"] * q, 2)),
        )
    return order_id


# ---------------------------------------------------------------------------
# Read helpers
# ---------------------------------------------------------------------------

def _with_aliases(row) -> dict:
    d = dict(row)
    d["aliases"] = json.loads(d.get("aliases") or "[]")
    return d


def list_products() -> list[dict]:
    with get_conn() as conn:
        return [_with_aliases(r) for r in conn.execute("SELECT * FROM products ORDER BY name")]


def list_shops() -> list[dict]:
    with get_conn() as conn:
        return [_with_aliases(r) for r in conn.execute("SELECT * FROM shops ORDER BY name")]


def list_salesmen() -> list[dict]:
    with get_conn() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM salesmen ORDER BY name")]


def get_order(order_id: int, conn=None) -> dict | None:
    if conn is None:
        with get_conn() as c:
            return get_order(order_id, c)
    row = conn.execute(
        "SELECT o.*, s.name AS shop_name, s.area AS shop_area, s.phone AS shop_phone, m.name AS salesman_name "
        "FROM orders o JOIN shops s ON s.id = o.shop_id JOIN salesmen m ON m.id = o.salesman_id "
        "WHERE o.id = ?", (order_id,)).fetchone()
    if not row:
        return None
    order = dict(row)
    order["items"] = [dict(r) for r in conn.execute(
        "SELECT i.*, p.name AS product_name FROM order_items i "
        "JOIN products p ON p.id = i.product_id WHERE i.order_id = ? ORDER BY i.id", (order_id,))]
    return order


def list_orders(limit: int = 50) -> list[dict]:
    with get_conn() as conn:
        ids = [r[0] for r in conn.execute(
            "SELECT id FROM orders ORDER BY created_at DESC, id DESC LIMIT ?", (limit,))]
        return [get_order(i, conn) for i in ids]


# ---------------------------------------------------------------------------
# Write operations
# ---------------------------------------------------------------------------

def create_order(data: dict) -> dict:
    """
    Prices and GST are always taken from the database, never trusted from the phone.
    Everything happens in ONE transaction: if any item fails (e.g. low stock),
    nothing is saved and no stock is reduced.
    """
    with get_conn() as conn:
        if not conn.execute("SELECT 1 FROM shops WHERE id = ?", (data["shop_id"],)).fetchone():
            raise OrderError("Unknown shop.")
        if not conn.execute("SELECT 1 FROM salesmen WHERE id = ?", (data["salesman_id"],)).fetchone():
            raise OrderError("Unknown salesman.")

        # merge duplicate lines: "2 kg rice" + "3 kg rice" = 5 kg rice
        merged: dict[int, float] = {}
        for it in data["items"]:
            merged[it["product_id"]] = merged.get(it["product_id"], 0) + it["qty"]

        lines = []
        for pid, qty in merged.items():
            row = conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
            if not row:
                raise OrderError(f"Unknown product id {pid}.")
            p = dict(row)
            if p["stock"] < qty:
                raise OrderError(
                    f"Only {p['stock']:g} {p['unit']} of {p['name']} left in stock "
                    f"(ordered {qty:g}).")
            lines.append((p, qty))

        order_id = _insert_order(conn, data["shop_id"], data["salesman_id"], lines,
                                 data.get("raw_text", ""), "new",
                                 data.get("lat"), data.get("lng"), now_str())
        for p, qty in lines:
            conn.execute("UPDATE products SET stock = stock - ? WHERE id = ?", (qty, p["id"]))
        return get_order(order_id, conn)


def update_shop_phone(shop_id: int, phone: str) -> dict:
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if len(digits) != 10 or digits[0] not in "6789":
        raise OrderError("Enter a valid 10-digit Indian mobile number.")
    with get_conn() as conn:
        if not conn.execute("SELECT 1 FROM shops WHERE id = ?", (shop_id,)).fetchone():
            raise OrderError("Unknown shop.")
        conn.execute("UPDATE shops SET phone = ? WHERE id = ?", (digits, shop_id))
        return _with_aliases(conn.execute("SELECT * FROM shops WHERE id = ?", (shop_id,)).fetchone())


def update_status(order_id: int, new_status: str) -> dict:
    with get_conn() as conn:
        order = get_order(order_id, conn)
        if not order:
            raise OrderError("Order not found.")
        if new_status not in STATUS_FLOW.get(order["status"], set()):
            raise OrderError(f"Cannot change order from '{order['status']}' to '{new_status}'.")
        conn.execute("UPDATE orders SET status = ? WHERE id = ?", (new_status, order_id))
        if new_status == "cancelled":
            for it in order["items"]:
                conn.execute("UPDATE products SET stock = stock + ? WHERE id = ?",
                             (it["qty"], it["product_id"]))
        return get_order(order_id, conn)


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

def dashboard() -> dict:
    today = now_ist().date()
    week_start = (today - timedelta(days=6)).isoformat()
    with get_conn() as conn:
        q = lambda sql, *a: conn.execute(sql, a)
        active = "status != 'cancelled'"

        t = q(f"SELECT COUNT(*), COALESCE(SUM(total), 0) FROM orders "
              f"WHERE date(created_at) = ? AND {active}", today.isoformat()).fetchone()
        pending = q("SELECT COUNT(*) FROM orders WHERE status IN ('new', 'packed')").fetchone()[0]

        by_day = {r[0]: r[1] for r in q(
            f"SELECT date(created_at), SUM(total) FROM orders "
            f"WHERE date(created_at) >= ? AND {active} GROUP BY 1", week_start)}
        daily = []
        for i in range(6, -1, -1):
            d = today - timedelta(days=i)
            daily.append({"date": d.isoformat(), "label": d.strftime("%a"),
                          "revenue": round(by_day.get(d.isoformat(), 0), 2)})

        top_products = [dict(r) for r in q(
            f"SELECT p.name, p.unit, SUM(i.qty) AS qty, ROUND(SUM(i.line_total), 2) AS revenue "
            f"FROM order_items i JOIN orders o ON o.id = i.order_id "
            f"JOIN products p ON p.id = i.product_id "
            f"WHERE date(o.created_at) >= ? AND o.{active} "
            f"GROUP BY p.id ORDER BY revenue DESC LIMIT 5", week_start)]

        salesmen = [dict(r) for r in q(
            f"SELECT m.name, COUNT(o.id) AS orders, ROUND(COALESCE(SUM(o.total), 0), 2) AS revenue "
            f"FROM salesmen m LEFT JOIN orders o ON o.salesman_id = m.id "
            f"AND date(o.created_at) >= ? AND o.{active} "
            f"GROUP BY m.id ORDER BY revenue DESC", week_start)]

        low_stock = [dict(r) for r in q(
            "SELECT name, unit, stock, reorder_level FROM products "
            "WHERE stock <= reorder_level ORDER BY stock * 1.0 / MAX(reorder_level, 1)")]

        inactive = []
        for r in q(f"SELECT s.name, s.area, MAX(o.created_at) AS last_order FROM shops s "
                   f"LEFT JOIN orders o ON o.shop_id = s.id AND o.{active} GROUP BY s.id"):
            last = r["last_order"]
            days = (today - date.fromisoformat(last[:10])).days if last else None
            if days is None or days >= 3:
                inactive.append({"name": r["name"], "area": r["area"], "days_since": days})
        inactive.sort(key=lambda x: -(x["days_since"] or 999))

    return {
        "today_orders": t[0],
        "today_revenue": round(t[1], 2),
        "pending_orders": pending,
        "daily": daily,
        "top_products": top_products,
        "salesmen": salesmen,
        "low_stock": low_stock,
        "inactive_shops": inactive,
    }
