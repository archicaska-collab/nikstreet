"""Начальное наполнение каталога демо-данными (запускается, если база пуста)."""
import json

from .db import connect

CLOTHES_COLORS = [
    {"name": "Серый", "hex": "#8A8A86"},
    {"name": "Чёрный", "hex": "#141414"},
    {"name": "Синий деним", "hex": "#3A4A6B"},
]

PRODUCTS = [
    dict(name="Шуба Urban Fur", description="Объёмная шуба в streetwear-стиле. Тёплая, мягкая, с широким силуэтом.",
         category="Одежда", subcategory="Шубы", collection="Urban Fur", price=24900, is_new=1,
         colors=[{"name": "Чёрный", "hex": "#141414"}], sizes={"XS": 3, "S": 5, "M": 5, "L": 2}),
    dict(name="Шуба Urban Fur, бежевая", description="Бежевый вариант объёмной шубы Urban Fur.",
         category="Одежда", subcategory="Шубы", collection="Urban Fur", price=26900, is_new=1,
         colors=[{"name": "Бежевый", "hex": "#CDBFA6"}], sizes={"S": 4, "M": 4, "L": 3}),
    dict(name="Джинсы Loose Reality",
         description="Широкие oversize-джинсы свободного кроя из плотного денима. Удобны в городе и легко сочетаются с худи, футболками и массивной обувью.",
         category="Одежда", subcategory="Джинсы", collection="Loose Reality", price=4900, is_new=1,
         colors=CLOTHES_COLORS,
         specs=["Тип: oversize-джинсы", "Крой: широкий, свободный", "Посадка: средняя / расслабленная", "Материал: плотный деним"],
         sizes={"XS": 4, "S": 8, "M": 8, "L": 5, "XL": 0}),
    dict(name="Джинсы Loose Reality, серые", description="Серые джинсы свободного кроя.",
         category="Одежда", subcategory="Джинсы", collection="Loose Reality", price=4900,
         colors=[{"name": "Серый", "hex": "#8A8A86"}], sizes={"XS": 2, "S": 5, "M": 5}),
    dict(name="Футболка с принтом", description="Хлопковая футболка с принтом прошлой коллекции.",
         category="Одежда", subcategory="Футболки", price=2900, old_price=3900, is_sale=1,
         colors=[{"name": "Белый", "hex": "#EEEEEA"}], sizes={"XS": 6, "S": 10, "M": 10, "L": 6}),
    dict(name="Футболка базовая", description="Базовая футболка свободного кроя.",
         category="Одежда", subcategory="Футболки", price=2500,
         colors=[{"name": "Чёрный", "hex": "#141414"}], sizes={"S": 9, "M": 9, "L": 7}),
    dict(name="Сапоги Heavy Step", description="Массивные сапоги с минималистичным дизайном.",
         category="Обувь", subcategory="Сапоги", collection="Heavy Step", price=12900, is_new=1,
         colors=[{"name": "Чёрный", "hex": "#141414"}], sizes={"37": 3, "38": 4, "39": 4, "40": 2}),
    dict(name="Кроссовки Heavy Step", description="Кроссовки на высокой подошве.",
         category="Обувь", subcategory="Кроссовки", collection="Heavy Step", price=8900, old_price=10900, is_sale=1,
         colors=[{"name": "Серый", "hex": "#8A8A86"}], sizes={"37": 2, "38": 3, "39": 3}),
    dict(name="Кольцо Chain", description="Металлическое кольцо в форме звена цепи.",
         category="Аксессуары", subcategory="Кольца", price=1900,
         colors=[], sizes={"Один размер": 20}),
    dict(name="Браслет Chain", description="Браслет-цепь в минималистичном стиле.",
         category="Аксессуары", subcategory="Браслеты", price=2200, old_price=2900, is_sale=1,
         colors=[], sizes={"Один размер": 15}),
]

LOOKS = [
    ("Ночной город", "Шуба Urban Fur, широкие джинсы и массивные сапоги.", [1, 3, 7]),
    ("Full street look", "Свободные джинсы, футболка с принтом и кроссовки.", [3, 5, 8]),
    ("Крыши и неон", "Базовая футболка, серые джинсы и аксессуары-цепи.", [4, 6, 10]),
]


def seed() -> None:
    conn = connect()
    try:
        if conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]:
            return
        conn.execute("BEGIN")
        for p in PRODUCTS:
            cur = conn.execute(
                """INSERT INTO products (name, description, category, subcategory, collection, price,
                   old_price, is_new, is_sale, colors, specs, images)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,'[]')""",
                (p["name"], p["description"], p["category"], p["subcategory"], p.get("collection", ""),
                 p["price"], p.get("old_price"), p.get("is_new", 0), p.get("is_sale", 0),
                 json.dumps(p.get("colors", []), ensure_ascii=False),
                 json.dumps(p.get("specs", []), ensure_ascii=False)),
            )
            for size, stock in p["sizes"].items():
                conn.execute("INSERT INTO product_sizes VALUES (?,?,?)", (cur.lastrowid, size, stock))
        for title, desc, ids in LOOKS:
            conn.execute("INSERT INTO looks (title, description, product_ids) VALUES (?,?,?)",
                         (title, desc, json.dumps(ids)))
        conn.execute("INSERT OR IGNORE INTO promo_codes VALUES ('NIK10', 10, 1)")
        conn.execute("COMMIT")
    finally:
        conn.close()


if __name__ == "__main__":
    from .db import init_db
    init_db()
    seed()
    print("База заполнена")
