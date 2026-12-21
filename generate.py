from collections import defaultdict
from datetime import datetime, timedelta
from random import Random

CATEGORIES = ["Кабель", "Мышь", "Клавиатура", "Наушники", "Монитор"]
WAREHOUSES = ["Москва", "Казань", "Самара"]
START = datetime(2025, 1, 1)


def copy(pg, table, columns, rows):
    with pg.cursor().copy(f"COPY {table} ({columns}) FROM STDIN") as stream:
        for row in rows:
            stream.write_row(row)


def products(first, last):
    for i in range(first, last + 1):
        category = (i - 1) % len(CATEGORIES)
        yield i, f"{CATEGORIES[category]} {i:03}", category + 1


def generate(pg, initial, count, seed=42):
    doc_id, last = pg.execute("SELECT id, occurred_at FROM documents ORDER BY id DESC LIMIT 1").fetchone() or (0, None)
    if initial:
        if doc_id:
            raise SystemExit("Склад уже заполнен. Для следующего дня используйте add.")
        start, days, n = START, 365, 300
        copy(pg, "categories", "id, name", enumerate(CATEGORIES, 1))
        copy(pg, "warehouses", "id, name", enumerate(WAREHOUSES, 1))
        copy(pg, "suppliers", "id, name", [(i, f"Поставщик {i:02}") for i in range(1, 16)])
        copy(pg, "products", "id, name, category_id", products(1, n))
    else:
        start = datetime.combine(last.date() + timedelta(days=1), datetime.min.time())
        days = 1
        n = pg.execute("SELECT max(id)+1 FROM products").fetchone()[0]
        copy(pg, "products", "id, name, category_id", products(n, n))

    rng = Random(seed + doc_id)
    stock = defaultdict(int)
    for w, p, q in pg.execute("SELECT warehouse_id, product_id, qty FROM stock"):
        stock[w, p] = q
    line_id = pg.execute("SELECT coalesce(max(id), 0) FROM lines").fetchone()[0]
    docs, lines = [], []
    for i in range(0, count, 2):
        doc_id += 1
        time = start + timedelta(seconds=i * days * 86400 // count)
        w = rng.randint(1, 3)
        # Первые модели встречаются чаще. В декабре объём отгрузок выше.
        pool = n // 3 if rng.random() < 0.4 else n
        items = rng.sample(range(1, pool + 1), min(2, count - i))
        if not initial and i == 0:
            items = [n, 1]
        limit = 12 if time.month == 12 else 8
        if any(stock[w, p] < limit for p in items):
            kind, supplier, src, dst = "IN", rng.randint(1, 15), None, w
        elif rng.random() < 0.15:
            kind, supplier, src, dst = "MOVE", None, w, (w + rng.randint(0, 1)) % 3 + 1
        else:
            kind, supplier, src, dst = "OUT", None, w, None
        docs.append((doc_id, time, kind, supplier, src, dst))
        for p in items:
            qty = rng.randint(8, 20) if kind == "IN" else rng.randint(1, limit)
            price = 100 + p * 13 + time.month * 4 + rng.randint(-10, 10)
            line_id += 1
            lines.append((line_id, doc_id, p, qty, price))
            if src:
                stock[src, p] -= qty
            if dst:
                stock[dst, p] += qty
        if len(docs) == 10000 or i + 2 >= count:
            copy(pg, "documents", "id, occurred_at, kind, supplier_id, src, dst", docs)
            copy(pg, "lines", "id, document_id, product_id, qty, price", lines)
            docs.clear()
            lines.clear()

    pg.execute("TRUNCATE stock")
    copy(pg, "stock", "warehouse_id, product_id, qty", ((w, p, q) for (w, p), q in stock.items()))
    print(f"{start.date()} — {time.date()} | товаров {n} | новых движений {count} | seed {seed}")


def edit(pg):
    pg.execute("UPDATE products SET name = name || ' +' WHERE id = 1")
    price = pg.execute("UPDATE lines SET price = price + 10 WHERE id = 1 RETURNING price").fetchone()[0]
    print(f"Изменены название товара 1 и цена движения 1. Новая цена {price}")


def bad(pg):
    doc = pg.execute("""INSERT INTO documents (id, occurred_at, kind, supplier_id, dst)
                        SELECT max(id)+1, max(occurred_at), 'IN', 1, 1 FROM documents
                        RETURNING id""").fetchone()[0]
    line = pg.execute("""INSERT INTO lines (id, document_id, product_id, qty, price)
                         SELECT max(id)+1, %s, 1, -5, 100 FROM lines RETURNING id""", (doc,)).fetchone()[0]
    print(f"Движение {line} с количеством −5")
