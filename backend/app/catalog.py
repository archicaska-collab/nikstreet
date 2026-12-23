"""Общие функции чтения товаров."""
import json
import sqlite3
from typing import Iterable


def _sizes_map(conn: sqlite3.Connection, ids: list[int]) -> dict[int, list[dict]]:
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    rows = conn.execute(
        f"SELECT product_id, size, stock FROM product_sizes WHERE product_id IN ({marks}) ORDER BY rowid", ids
    ).fetchall()
    out: dict[int, list[dict]] = {i: [] for i in ids}
    for r in rows:
        out[r["product_id"]].append({"size": r["size"], "stock": r["stock"]})
    return out


def build_products(conn: sqlite3.Connection, rows: Iterable[sqlite3.Row]) -> list[dict]:
    rows = list(rows)
    sizes = _sizes_map(conn, [r["id"] for r in rows])
    result = []
    for r in rows:
        result.append({
            "id": r["id"],
            "name": r["name"],
            "description": r["description"],
            "category": r["category"],
            "subcategory": r["subcategory"],
            "collection": r["collection"],
            "price": r["price"],
            "old_price": r["old_price"],
            "is_new": bool(r["is_new"]),
            "is_sale": bool(r["is_sale"]),
            "active": bool(r["active"]),
            "colors": json.loads(r["colors"]),
            "specs": json.loads(r["specs"]),
            "images": json.loads(r["images"]),
            "sizes": sizes.get(r["id"], []),
        })
    return result
