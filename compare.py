from decimal import Decimal
from statistics import median
from time import perf_counter

from etl import ch


def numbers(row):
    return tuple(map(Decimal, row.split("\t")))


def check(pg):
    source = pg.execute("""
        SELECT count(*), sum(qty) FILTER (WHERE kind='IN'), sum(qty) FILTER (WHERE kind='OUT'),
               sum(qty) FILTER (WHERE kind='MOVE'), sum(qty*price) FILTER (WHERE kind!='MOVE')
        FROM etl.valid_movements""").fetchone()
    facts = numbers(ch("""
        SELECT count(), sumIf(qty, kind='IN'), sumIf(qty, kind='OUT'),
               sumIf(qty, kind='MOVE'), sumIf(amount, kind!='MOVE')
        FROM fact_movement"""))
    marts = numbers(ch("""
        SELECT sum(operations), sum(received), sum(shipped),
               sum(moved_in), sum(turnover), sum(moved_out)
        FROM mart_turnover"""))
    duplicates = ch("SELECT count() - uniqExact(source_id) FROM fact_movement")
    stock = pg.execute("SELECT warehouse_id, product_id, qty FROM stock ORDER BY 1,2").fetchall()
    balances = ch("""SELECT warehouse_id, product_id, balance FROM mart_stock
                     WHERE day=(SELECT max(day) FROM mart_stock) ORDER BY 1,2""")
    actual = [numbers(row) for row in balances.splitlines()]
    source_count, *source_totals = source
    fact_count, *fact_totals = facts
    operations, *mart_totals, moved_out = marts
    print("                 Приход    Отгрузка   Перенос      Оборот, руб.")
    for label, totals in (("PostgreSQL", source_totals), ("ClickHouse", fact_totals), ("Витрины", mart_totals)):
        received, shipped, moved, amount = totals
        print(f"{label:12} {received:10} {shipped:10} {moved:9} {amount:17.2f}")
    print(f"Движений в источнике {source_count}, в DWH {fact_count}, операций на складах {operations}")
    print(f"Дублей фактов {duplicates} | остаток по {len(stock)} парам склад/товар {sum(r[2] for r in stock)}")
    if not (source_count == fact_count and source_totals == fact_totals == mart_totals
            and moved_out == mart_totals[2] and duplicates == "0" and stock == actual):
        raise SystemExit("Расхождение итогов")
    print("Итоги и остатки совпадают")


TASKS = [
    ("Топ-10 товаров по числу движений",
     "SELECT product_id, count(*) AS n FROM etl.valid_movements GROUP BY product_id ORDER BY n DESC, product_id LIMIT 10",
     "SELECT product_id, count() AS n FROM fact_movement GROUP BY product_id ORDER BY n DESC, product_id LIMIT 10"),
    ("Отгрузки по складам и месяцам",
     """SELECT src, to_char(occurred_at,'YYYYMM')::int, sum(qty) FROM etl.valid_movements
        WHERE kind='OUT' GROUP BY 1,2 ORDER BY 1,2""",
     """SELECT src, toYYYYMM(day), sum(qty) FROM fact_movement
        WHERE kind='OUT' GROUP BY src, toYYYYMM(day) ORDER BY src, toYYYYMM(day)"""),
    ("Сумма закупок по поставщикам",
     """SELECT supplier_id, sum(qty*price) FROM etl.valid_movements
        WHERE kind='IN' GROUP BY supplier_id ORDER BY supplier_id""",
     """SELECT supplier_id, sum(qty*price) FROM fact_movement
        WHERE kind='IN' GROUP BY supplier_id ORDER BY supplier_id"""),
]


def benchmark(pg):
    print(f"Движений {ch('SELECT count() FROM fact_movement')}")
    for title, postgres, clickhouse in TASKS:
        print(title)
        expected = pg.execute(postgres).fetchall()
        actual = [numbers(row) for row in ch(clickhouse).splitlines()]
        if expected != actual:
            raise SystemExit("Результаты запросов различаются")
        for db, run in (("PostgreSQL", lambda: pg.execute(postgres).fetchall()),
                        ("ClickHouse", lambda: ch(clickhouse))):
            times = []
            for _ in range(5):
                start = perf_counter()
                run()
                times.append((perf_counter() - start) * 1000)
            print(f"{db:12} " + "  ".join(f"{t:.2f}" for t in times)
                  + f"  | медиана {median(times):.2f} мс")
