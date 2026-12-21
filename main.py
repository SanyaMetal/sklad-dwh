import sys

import psycopg

from compare import benchmark, check
from etl import ch, load, sql
from generate import bad, edit, generate


def show_pg(pg, query):
    data = pg.execute(query)
    print(" | ".join(c.name for c in data.description))
    for row in data:
        print(" | ".join("" if value is None else str(value) for value in row))


def run(pg, command, *args):
    if command in ("init", "add", "edit", "bad"):
        with pg.transaction():
            if command == "init":
                generate(pg, True, int(args[0]) if args else 500000)
            elif command == "add":
                generate(pg, False, 1000)
            elif command == "edit":
                edit(pg)
            else:
                bad(pg)
    elif command in ("load", "fail"):
        load(pg, fail=command == "fail")
    elif command == "log":
        show_pg(pg, """SELECT batch_id, started_at::time(0), status, rows_read, rows_loaded,
                              rows_rejected, error_message FROM etl.batches ORDER BY batch_id DESC LIMIT 10""")
    elif command == "check":
        check(pg)
    elif command == "bench":
        benchmark(pg)
    elif command == "query":
        for i, query in enumerate(sql("analytics"), 1):
            if not args or i == int(args[0]):
                print(query.strip().splitlines()[0])
                print(ch(query + " FORMAT PrettyCompactMonoBlock"))
    elif command == "pg":
        show_pg(pg, " ".join(args))
    elif command == "ch":
        print(ch(" ".join(args).rstrip(";") + " FORMAT PrettyCompactMonoBlock"))
    else:
        print("init [500000] | add | edit | bad | load | fail | log | check | query [1..10] | bench | pg SQL | ch SQL")


if __name__ == "__main__":
    with psycopg.connect("host=pg dbname=sklad user=postgres password=sklad", autocommit=True) as db:
        try:
            run(db, *(sys.argv[1:] or ["help"]))
        except RuntimeError as error:
            sys.exit(str(error))
