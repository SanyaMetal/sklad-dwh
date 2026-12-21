from http.client import HTTPConnection
from pathlib import Path


def sql(name):
    return Path(f"sql/{name}.sql").read_text(encoding="utf-8").strip().rstrip(";").split(";")


clickhouse = HTTPConnection("ch", 8123)


def ch(query):
    clickhouse.request("POST", "/?database=sklad&user=sklad&password=sklad", query.encode())
    response = clickhouse.getresponse()
    data = response.read().decode().rstrip("\n")
    if response.status != 200:
        raise RuntimeError(data)
    return data


def stage(pg, batch):
    since = pg.execute("""SELECT coalesce(max(started_at), timestamp '1970-01-01')
                          FROM etl.batches WHERE status = 'ok'""").fetchone()[0]
    with pg.transaction():
        for query in sql("extract"):
            pg.execute(query, {"since": since, "batch": batch})
        for query in sql("quality"):
            pg.execute(query)
        rejected = pg.execute("SELECT count(*) FROM etl.quarantine WHERE batch_id=%s", (batch,)).fetchone()[0]
        total = pg.execute("SELECT count(*) FROM etl.stage").fetchone()[0]
        pg.execute("UPDATE etl.batches SET rows_read=%s, rows_rejected=%s WHERE batch_id=%s",
                   (total, rejected, batch))
    print(f"Пакет {batch} | движений в staging {total} | отклонено {rejected}")
    return total, rejected


def source(table):
    return f"postgresql('pg:5432', 'sklad', '{table}', 'postgres', 'sklad', 'etl')"


def remove_keys(target, key, staging):
    ch(f"""DELETE FROM {target} WHERE {key} IN (SELECT {key} FROM {source(staging)})
           SETTINGS lightweight_deletes_sync=2""")


def load(pg, fail=False):
    batch = pg.execute("INSERT INTO etl.batches DEFAULT VALUES RETURNING batch_id").fetchone()[0]
    try:
        total, rejected = stage(pg, batch)
        for dim in ("product", "supplier", "warehouse"):
            table = f"stg_{dim}"
            size = pg.execute(f"SELECT count(*) FROM etl.{table}").fetchone()[0]
            if size:
                remove_keys(f"dim_{dim}", "id", table)
                ch(f"INSERT INTO dim_{dim} SELECT * FROM {source(table)}")
                print(f"dim_{dim} | обработано {size}")

        if total:
            remove_keys("fact_movement", "source_id", "stage")
            ch(f"""INSERT INTO fact_movement
                   SELECT source_id, document_id, occurred_at, upper(trim(kind)),
                          ifNull(supplier_id,0), ifNull(src,0), ifNull(dst,0), product_id, qty, price
                   FROM {source('accepted')}""")
            pg.execute("UPDATE etl.batches SET rows_loaded=%s WHERE batch_id=%s", (total - rejected, batch))
            if fail:
                raise RuntimeError("Учебный сбой после записи фактов, до обновления витрин")
            for query in sql("marts"):
                ch(query)
        pg.execute("UPDATE etl.batches SET status='ok', finished_at=now() WHERE batch_id=%s", (batch,))
        print(f"Загружено движений {total - rejected} | ok")
    except Exception as error:
        pg.execute("""UPDATE etl.batches SET status='failed', finished_at=now(), error_message=%s
                      WHERE batch_id=%s""", (str(error), batch))
        raise
