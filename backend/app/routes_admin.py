"""API администратора: вход, товары, заказы, загрузка изображений."""
import json
import re
import sqlite3
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from .catalog import build_products
from .db import UPLOAD_DIR, get_db
from .schemas import LoginIn, LookIn, ProductIn, SiteImageIn, StatusIn
from .security import check_credentials, create_session, require_admin

router = APIRouter(prefix="/api/admin")

ALLOWED_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
MAX_UPLOAD = 5 * 1024 * 1024


@router.post("/login")
def login(data: LoginIn, conn: sqlite3.Connection = Depends(get_db)):
    if not check_credentials(data.login, data.password):
        raise HTTPException(401, "Неверный логин или пароль")
    return {"token": create_session(conn)}


@router.post("/logout")
def logout(token: str = Depends(require_admin), conn: sqlite3.Connection = Depends(get_db)):
    conn.execute("DELETE FROM admin_sessions WHERE token = ?", (token,))
    return {"ok": True}


@router.get("/stats", dependencies=[Depends(require_admin)])
def stats(conn: sqlite3.Connection = Depends(get_db)):
    one = lambda sql: conn.execute(sql).fetchone()[0]
    low = conn.execute(
        """SELECT p.id, p.name, s.size, s.stock FROM product_sizes s JOIN products p ON p.id = s.product_id
           WHERE p.active = 1 AND s.stock <= 2 ORDER BY s.stock, p.name LIMIT 10"""
    ).fetchall()
    return {
        "orders_total": one("SELECT COUNT(*) FROM orders"),
        "orders_new": one("SELECT COUNT(*) FROM orders WHERE status = 'new'"),
        "revenue": one("SELECT COALESCE(SUM(total), 0) FROM orders WHERE status != 'cancelled'"),
        "products": one("SELECT COUNT(*) FROM products WHERE active = 1"),
        "low_stock": [dict(r) for r in low],
    }


# ---------- товары ----------

def _save_product(conn: sqlite3.Connection, product_id: int | None, d: ProductIn) -> int:
    fields = (d.name.strip(), d.description.strip(), d.category, d.subcategory.strip(), d.collection.strip(),
              d.price, d.old_price, int(d.is_new), int(d.is_sale), int(d.active),
              json.dumps([c.model_dump() for c in d.colors], ensure_ascii=False),
              json.dumps([s.strip() for s in d.specs if s.strip()], ensure_ascii=False),
              json.dumps(d.images))
    conn.execute("BEGIN IMMEDIATE")
    try:
        if product_id is None:
            cur = conn.execute(
                """INSERT INTO products (name, description, category, subcategory, collection, price, old_price,
                   is_new, is_sale, active, colors, specs, images) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""", fields)
            product_id = cur.lastrowid
        else:
            conn.execute(
                """UPDATE products SET name=?, description=?, category=?, subcategory=?, collection=?, price=?,
                   old_price=?, is_new=?, is_sale=?, active=?, colors=?, specs=?, images=? WHERE id=?""",
                (*fields, product_id))
            conn.execute("DELETE FROM product_sizes WHERE product_id = ?", (product_id,))
        seen = set()
        for s in d.sizes:
            if s.size in seen:
                raise HTTPException(422, f"Размер {s.size} указан дважды")
            seen.add(s.size)
            conn.execute("INSERT INTO product_sizes VALUES (?,?,?)", (product_id, s.size.strip(), s.stock))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return product_id


@router.get("/products", dependencies=[Depends(require_admin)])
def admin_products(conn: sqlite3.Connection = Depends(get_db)):
    return build_products(conn, conn.execute("SELECT * FROM products ORDER BY id DESC").fetchall())


@router.post("/products", status_code=201, dependencies=[Depends(require_admin)])
def create_product(data: ProductIn, conn: sqlite3.Connection = Depends(get_db)):
    pid = _save_product(conn, None, data)
    return build_products(conn, [conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()])[0]


@router.put("/products/{product_id}", dependencies=[Depends(require_admin)])
def update_product(product_id: int, data: ProductIn, conn: sqlite3.Connection = Depends(get_db)):
    if not conn.execute("SELECT 1 FROM products WHERE id = ?", (product_id,)).fetchone():
        raise HTTPException(404, "Товар не найден")
    _save_product(conn, product_id, data)
    return build_products(conn, [conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()])[0]


@router.delete("/products/{product_id}", dependencies=[Depends(require_admin)])
def delete_product(product_id: int, conn: sqlite3.Connection = Depends(get_db)):
    # товар из заказов не удаляем физически: скрываем с витрины, чтобы сохранить историю
    used = conn.execute("SELECT 1 FROM order_items WHERE product_id = ? LIMIT 1", (product_id,)).fetchone()
    if used:
        conn.execute("UPDATE products SET active = 0 WHERE id = ?", (product_id,))
        return {"ok": True, "hidden": True}
    conn.execute("DELETE FROM products WHERE id = ?", (product_id,))
    return {"ok": True, "hidden": False}


@router.post("/upload", dependencies=[Depends(require_admin)])
async def upload(file: UploadFile = File(...)):
    ext = ALLOWED_TYPES.get(file.content_type or "")
    if not ext:
        raise HTTPException(415, "Допустимы JPG, PNG и WEBP")
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "Файл больше 5 МБ")
    name = f"{uuid.uuid4().hex}{ext}"
    (UPLOAD_DIR / name).write_bytes(data)
    return {"url": f"/uploads/{name}"}


# ---------- образы ----------

def _look_out(r: sqlite3.Row) -> dict:
    return {"id": r["id"], "title": r["title"], "description": r["description"],
            "product_ids": json.loads(r["product_ids"])}


def _clean_ids(conn: sqlite3.Connection, ids: list[int]) -> list[int]:
    ids = list(dict.fromkeys(ids))  # без повторов, порядок сохраняем
    if ids:
        found = {r[0] for r in conn.execute(f"SELECT id FROM products WHERE id IN ({','.join('?' * len(ids))})", ids)}
        missing = [i for i in ids if i not in found]
        if missing:
            raise HTTPException(422, f"Товар №{missing[0]} не найден")
    return ids


@router.get("/looks", dependencies=[Depends(require_admin)])
def admin_looks(conn: sqlite3.Connection = Depends(get_db)):
    return [_look_out(r) for r in conn.execute("SELECT * FROM looks ORDER BY id").fetchall()]


@router.post("/looks", status_code=201, dependencies=[Depends(require_admin)])
def create_look(data: LookIn, conn: sqlite3.Connection = Depends(get_db)):
    ids = _clean_ids(conn, data.product_ids)
    cur = conn.execute("INSERT INTO looks (title, description, product_ids) VALUES (?,?,?)",
                       (data.title.strip(), data.description.strip(), json.dumps(ids)))
    return _look_out(conn.execute("SELECT * FROM looks WHERE id = ?", (cur.lastrowid,)).fetchone())


@router.put("/looks/{look_id}", dependencies=[Depends(require_admin)])
def update_look(look_id: int, data: LookIn, conn: sqlite3.Connection = Depends(get_db)):
    if not conn.execute("SELECT 1 FROM looks WHERE id = ?", (look_id,)).fetchone():
        raise HTTPException(404, "Образ не найден")
    ids = _clean_ids(conn, data.product_ids)
    conn.execute("UPDATE looks SET title = ?, description = ?, product_ids = ? WHERE id = ?",
                 (data.title.strip(), data.description.strip(), json.dumps(ids), look_id))
    return _look_out(conn.execute("SELECT * FROM looks WHERE id = ?", (look_id,)).fetchone())


@router.delete("/looks/{look_id}", dependencies=[Depends(require_admin)])
def delete_look(look_id: int, conn: sqlite3.Connection = Depends(get_db)):
    conn.execute("DELETE FROM looks WHERE id = ?", (look_id,))
    conn.execute("DELETE FROM site_images WHERE key = ?", (f"look-{look_id}",))
    return {"ok": True}


# ---------- картинки оформления сайта ----------

SLOT_RE = re.compile(r"^(hero|about|look-\d+|cat-\S{1,30})$")


def _check_slot(key: str) -> None:
    if not SLOT_RE.match(key):
        raise HTTPException(404, "Неизвестное место для картинки")


@router.put("/site-images/{key}", dependencies=[Depends(require_admin)])
def set_site_image(key: str, data: SiteImageIn, conn: sqlite3.Connection = Depends(get_db)):
    _check_slot(key)
    conn.execute("INSERT INTO site_images (key, url) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET url = excluded.url",
                 (key, data.url))
    return {"key": key, "url": data.url}


@router.delete("/site-images/{key}", dependencies=[Depends(require_admin)])
def delete_site_image(key: str, conn: sqlite3.Connection = Depends(get_db)):
    _check_slot(key)
    conn.execute("DELETE FROM site_images WHERE key = ?", (key,))
    return {"ok": True}


# ---------- заказы ----------

@router.get("/orders", dependencies=[Depends(require_admin)])
def admin_orders(status: str | None = None, conn: sqlite3.Connection = Depends(get_db)):
    sql, args = "SELECT * FROM orders", []
    if status:
        sql += " WHERE status = ?"; args.append(status)
    orders = [dict(r) for r in conn.execute(sql + " ORDER BY id DESC", args).fetchall()]
    for o in orders:
        o["items"] = [dict(r) for r in conn.execute("SELECT * FROM order_items WHERE order_id = ?", (o["id"],))]
    return orders


@router.patch("/orders/{order_id}/status", dependencies=[Depends(require_admin)])
def set_status(order_id: int, data: StatusIn, conn: sqlite3.Connection = Depends(get_db)):
    row = conn.execute("SELECT status FROM orders WHERE id = ?", (order_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Заказ не найден")
    conn.execute("BEGIN IMMEDIATE")
    try:
        # при отмене возвращаем товар на склад (один раз)
        if data.status == "cancelled" and row["status"] != "cancelled":
            for it in conn.execute("SELECT product_id, size, qty FROM order_items WHERE order_id = ?", (order_id,)).fetchall():
                conn.execute("UPDATE product_sizes SET stock = stock + ? WHERE product_id = ? AND size = ?",
                             (it["qty"], it["product_id"], it["size"]))
        elif row["status"] == "cancelled" and data.status != "cancelled":
            raise HTTPException(409, "Отменённый заказ нельзя вернуть в работу")
        conn.execute("UPDATE orders SET status = ? WHERE id = ?", (data.status, order_id))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return {"ok": True}
