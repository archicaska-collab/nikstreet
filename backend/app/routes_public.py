"""Публичное API магазина."""
import json
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query

from .catalog import build_products
from .db import get_db
from .schemas import OrderIn, PromoIn

router = APIRouter(prefix="/api")

DELIVERY_COST = {"cdek": 350, "post": 250, "pickup": 0}


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/products")
def list_products(
    category: str | None = None,
    sub: str | None = None,
    q: str | None = None,
    size: list[str] = Query(default=[]),
    collection: list[str] = Query(default=[]),
    price_min: int | None = None,
    price_max: int | None = None,
    sale: bool = False,
    new: bool = False,
    sort: str = Query(default="new", pattern="^(new|asc|desc)$"),
    conn: sqlite3.Connection = Depends(get_db),
):
    where, args = ["p.active = 1"], []
    if category:
        where.append("p.category = ?"); args.append(category)
    if sub:
        where.append("p.subcategory = ?"); args.append(sub)
    if sale:
        where.append("p.is_sale = 1")
    if new:
        where.append("p.is_new = 1")
    if price_min is not None:
        where.append("p.price >= ?"); args.append(price_min)
    if price_max is not None:
        where.append("p.price <= ?"); args.append(price_max)
    if collection:
        where.append(f"p.collection IN ({','.join('?' * len(collection))})"); args += collection
    if size:
        where.append(
            "EXISTS (SELECT 1 FROM product_sizes s WHERE s.product_id = p.id AND s.stock > 0 "
            f"AND s.size IN ({','.join('?' * len(size))}))"
        )
        args += size
    order = {"new": "p.is_new DESC, p.id DESC", "asc": "p.price ASC", "desc": "p.price DESC"}[sort]
    rows = conn.execute(f"SELECT p.* FROM products p WHERE {' AND '.join(where)} ORDER BY {order}", args).fetchall()
    if q:  # LIKE в SQLite не учитывает регистр кириллицы, поэтому ищем в Python
        needle = q.strip().lower()
        rows = [r for r in rows if needle in r["name"].lower()]
    items = build_products(conn, rows)
    return {"items": items, "total": len(items)}


@router.get("/products/{product_id}")
def get_product(product_id: int, conn: sqlite3.Connection = Depends(get_db)):
    row = conn.execute("SELECT * FROM products WHERE id = ? AND active = 1", (product_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Товар не найден")
    product = build_products(conn, [row])[0]
    similar = conn.execute(
        """SELECT * FROM products WHERE active = 1 AND id != ? AND (subcategory = ? OR category = ?)
           ORDER BY (subcategory = ?) DESC, id DESC LIMIT 4""",
        (product_id, row["subcategory"], row["category"], row["subcategory"]),
    ).fetchall()
    return {**product, "similar": build_products(conn, similar)}


@router.get("/collections")
def collections(conn: sqlite3.Connection = Depends(get_db)):
    rows = conn.execute(
        "SELECT DISTINCT collection FROM products WHERE active = 1 AND collection != '' ORDER BY collection"
    ).fetchall()
    return [r["collection"] for r in rows]


@router.get("/site-images")
def site_images(conn: sqlite3.Connection = Depends(get_db)):
    """Картинки оформления сайта (главный экран, «О бренде», плитки категорий, образы)."""
    return {r["key"]: r["url"] for r in conn.execute("SELECT key, url FROM site_images")}


@router.get("/looks")
def looks(conn: sqlite3.Connection = Depends(get_db)):
    out = []
    for r in conn.execute("SELECT * FROM looks ORDER BY id").fetchall():
        ids = json.loads(r["product_ids"])
        prods = []
        if ids:
            rows = conn.execute(
                f"SELECT * FROM products WHERE active = 1 AND id IN ({','.join('?' * len(ids))})", ids
            ).fetchall()
            prods = build_products(conn, rows)
            pos = {pid: i for i, pid in enumerate(ids)}  # порядок, как выбрал администратор
            prods.sort(key=lambda p: pos[p["id"]])
        out.append({"id": r["id"], "title": r["title"], "description": r["description"],
                    "image": r["image"], "products": prods})
    return out


def _promo_percent(conn: sqlite3.Connection, code: str | None) -> int:
    if not code:
        return 0
    row = conn.execute("SELECT percent FROM promo_codes WHERE code = ? AND active = 1", (code.strip().upper(),)).fetchone()
    return row["percent"] if row else 0


@router.post("/promo/check")
def check_promo(data: PromoIn, conn: sqlite3.Connection = Depends(get_db)):
    percent = _promo_percent(conn, data.code)
    if not percent:
        raise HTTPException(404, "Промокод не найден")
    return {"code": data.code.strip().upper(), "percent": percent}


@router.post("/quote")
def quote(data: OrderIn, conn: sqlite3.Connection = Depends(get_db)):
    """Расчёт суммы без создания заказа (используется корзиной)."""
    return _calc(conn, data)[0]


def _calc(conn: sqlite3.Connection, data: OrderIn):
    lines, subtotal, has_new = [], 0, False
    for it in data.items:
        p = conn.execute("SELECT * FROM products WHERE id = ? AND active = 1", (it.product_id,)).fetchone()
        if not p:
            raise HTTPException(422, f"Товар №{it.product_id} недоступен")
        s = conn.execute("SELECT stock FROM product_sizes WHERE product_id = ? AND size = ?", (it.product_id, it.size)).fetchone()
        if not s:
            raise HTTPException(422, f"Для «{p['name']}» нет размера {it.size}")
        if s["stock"] < it.qty:
            raise HTTPException(409, f"«{p['name']}», размер {it.size}: в наличии только {s['stock']} шт.")
        subtotal += p["price"] * it.qty
        has_new = has_new or bool(p["is_new"])
        lines.append((p, it))
    percent = _promo_percent(conn, data.promo)
    discount = subtotal * percent // 100
    delivery_cost = 0 if has_new else DELIVERY_COST[data.delivery]
    summary = {"subtotal": subtotal, "discount": discount, "delivery_cost": delivery_cost,
               "total": subtotal - discount + delivery_cost, "free_delivery": has_new}
    return summary, lines, percent


@router.post("/orders", status_code=201)
def create_order(data: OrderIn, conn: sqlite3.Connection = Depends(get_db)):
    if data.delivery != "pickup" and len(data.address.strip()) < 5:
        raise HTTPException(422, "Укажите адрес доставки")
    conn.execute("BEGIN IMMEDIATE")
    try:
        summary, lines, percent = _calc(conn, data)
        cur = conn.execute(
            """INSERT INTO orders (name, phone, email, delivery, address, payment, comment, promo,
               subtotal, discount, delivery_cost, total) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (data.name.strip(), data.phone, data.email, data.delivery, data.address.strip(), data.payment,
             data.comment.strip(), data.promo.strip().upper() if percent and data.promo else None,
             summary["subtotal"], summary["discount"], summary["delivery_cost"], summary["total"]),
        )
        order_id = cur.lastrowid
        number = f"NS-{10000 + order_id}"
        conn.execute("UPDATE orders SET number = ? WHERE id = ?", (number, order_id))
        for p, it in lines:
            conn.execute(
                "INSERT INTO order_items (order_id, product_id, name, size, color, price, qty) VALUES (?,?,?,?,?,?,?)",
                (order_id, p["id"], p["name"], it.size, it.color, p["price"], it.qty),
            )
            conn.execute("UPDATE product_sizes SET stock = stock - ? WHERE product_id = ? AND size = ?",
                         (it.qty, p["id"], it.size))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return {"number": number, **summary}
